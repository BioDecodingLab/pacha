"""The enumerations of the catalog and of the conceptual model, one class each.

A fixed list of values is an enumeration (C8 of D-1066). Each member keeps the design's own word as
its value, and its name is that word in capitals.

tools/skeletons writes this file from the operations catalog and the conceptual model.
"""

# pylint: disable=too-many-lines  # The generator writes every item of the design here.

from enum import StrEnum


class AcceptanceScope(StrEnum):
    """The values that ProposalAcceptance.scope takes."""

    ONE_VALUE = "OneValue"
    ANIMAL_VALUES = "AnimalValues"
    FIELD_FOR_ALL_ANIMALS = "FieldForAllAnimals"
    AGREED_VALUES = "AgreedValues"


class AcceptanceTargetKind(StrEnum):
    """The values that TargetChange.target takes.

    The same values serve TargetInForce.target, TargetReading.target, TargetSetting.target and
    AcceptanceTarget.kind.

    The acceptance checklist keeps five targets as PACHA's defaults and adds a ghost target for
    models of individuals (D-474). The coordinator changes five acceptance targets, signed and
    versioned; each evaluation records the targets it was judged on (D-919). The precision target
    and 30 test tracks decide only which categories are automated, never the model's verdict
    (D-839).

    A coordinator changes five kinds: every kind but the ghosts and the minimum of test tracks for
    F1, which an expert raises for a species (D-919, D-964).
    """

    ANIMAL_RECALL_PER_SEQUENCE = "animal recall per sequence"
    F1_DROP = "F1 drop"
    CALIBRATION_ERROR = "calibration error"
    GHOSTS = "ghosts"
    PRECISION = "precision"
    MINIMUM_TEST_TRACKS_FOR_AUTOMATION = "minimum test tracks for automation"
    MINIMUM_TEST_TRACKS_FOR_F1 = "minimum test tracks for F1"


class AccountKind(StrEnum):
    """The values that StorageFacts.account_kind takes.

    The same values serve StorageSetup.account_kind, the argument account_kind of get_storage_facts,
    the argument account_kind of list_client_audiences and the argument account_kind of
    list_client_guide_steps.
    """

    PERSONAL = "Personal"
    ORGANISATION = "Organisation"


class AdjustmentKind(StrEnum):
    """The values that ProposalAdjustment.kind takes."""

    MOVE = "Move"
    MERGE = "Merge"
    SPLIT = "Split"
    OVERRIDE_DIFFICULTY = "OverrideDifficulty"


class AdmittedAccounts(StrEnum):
    """The values that AudienceOption.admits takes."""

    WORKSPACE_ACCOUNTS_ONLY = "WorkspaceAccountsOnly"
    ANY_GOOGLE_ACCOUNT = "AnyGoogleAccount"


class AgreementMark(StrEnum):
    """The values that FieldAlphaFigure.mark takes."""

    CAN_BE_TRUSTED = "CanBeTrusted"
    TENTATIVE_CONCLUSIONS = "TentativeConclusions"
    NOT_ENOUGH = "NotEnough"


class AnalysisInputKind(StrEnum):
    """The values that AnalysisInputFile.kind takes."""

    DETECTION_HISTORY = "DetectionHistory"
    CAPTURE_HISTORY = "CaptureHistory"
    CAMERA_FILE = "CameraFile"
    CAMTRAP_R_RECORD_TABLE = "CamtrapRRecordTable"
    CAMERA_TABLE = "CameraTable"
    CAMERA_OPERATION_MATRIX = "CameraOperationMatrix"


class AnalysisInputsChoice(StrEnum):
    """The values that AnalysisInputsRequest.kind takes."""

    DETECTION_HISTORIES = "DetectionHistories"
    CAPTURE_HISTORIES_WITH_CAMERA_FILE = "CaptureHistoriesWithCameraFile"
    CAMTRAP_R_TABLES = "CamtrapRTables"


class AnswerDisposition(StrEnum):
    """The values that cancel_batch takes as answers."""

    KEEP = "Keep"
    DISCARD = "Discard"


class AnswerGranularity(StrEnum):
    """The values that FieldToAnswer.answer_granularity takes.

    The same values serve ObservationFieldDraft.answer_granularity,
    ObservationFieldView.answer_granularity and ObservationField.answer_granularity.

    A new field takes one answer per animal or time ranges along the track, as its creator chooses
    (D-804).
    """

    ONE_ANSWER_PER_ANIMAL = "one answer per animal"
    TIME_RANGES_ALONG_THE_TRACK = "time ranges along the track"


class AnswerKind(StrEnum):
    """The values that Answer.kind takes.

    The same values serve AnswerView.kind, FieldAnswer.kind and Answer.answer_kind.

    An annotator's unknown is not a vote and sends the field to experts; an expert's unknown is a
    vote (D-249). An annotator's not visible is a value that counts; her unknown is a flag that
    sends the field to an expert (D-564).
    """

    VALUE = "value"
    NOT_VISIBLE = "not visible"
    UNKNOWN = "unknown"


class AnswerOrigin(StrEnum):
    """The values that FieldAnswer.origin takes."""

    ACCEPTED_PROPOSAL = "AcceptedProposal"
    CHOSEN_BY_ANNOTATOR = "ChosenByAnnotator"


class AnswerPlace(StrEnum):
    """The values that get_answer_place returns."""

    REVIEW_BATCH = "ReviewBatch"
    ANNOTATE_SEQUENCE = "AnnotateSequence"
    ANOTHER_EXPERT_OR_SPECIALIST = "AnotherExpertOrSpecialist"


class AnswerSource(StrEnum):
    """The values that AnswerChoice.chosen_source takes."""

    EPICOLLECT = "Epicollect"
    COORDINATOR = "Coordinator"


class ArrivalClockSource(StrEnum):
    """The values that ClockErrorOnArrival.source takes."""

    VISIT_ANSWER = "VisitAnswer"
    ARRIVAL_PHOTO = "ArrivalPhoto"
    NO_EVIDENCE = "NoEvidence"


class AssignmentKind(StrEnum):
    """The values that AssignmentRow.kind takes.

    The same values serve AssignmentSummary.kind, the argument kind of get_open_assignment and
    Assignment.kind.

    Escalation records the hand-off as a new assignment to the expert chosen; no new state is added
    (D-174). Review happens only in review batches cut from the review queue of doubtful fields;
    escalation to a named person stays direct (D-343).
    """

    ANNOTATION = "annotation"
    REVIEW = "review"
    ESCALATION = "escalation"


class AssignmentState(StrEnum):
    """The values that AssignmentFilter.state takes.

    The same values serve AssignmentRow.state, AssignmentSummary.state, ClosingView.state,
    HandBackResult.state and Assignment.state.

    Complete is terminal for an assignment; rework is a new assignment; the old one keeps its record
    (D-167). A hand-back closes the assignment as Handed back; the next person receives a new
    assignment (D-346).

    Spanish: Emitida, En curso, Completada, Devuelta, Reasignada, Cancelada.
    """

    ISSUED = "Issued"
    BEING_WORKED = "Being worked"
    COMPLETE = "Complete"
    HANDED_BACK = "Handed back"
    REASSIGNED = "Reassigned"
    CANCELLED = "Cancelled"


class AuditModel(StrEnum):
    """The values that AuditFinding.found_by takes.

    The same values serve AuditDisagreement.found_by.

    The audit sends a field to experts when MACE or the hierarchical model favours another value
    above 70% (D-739).
    """

    MACE = "MACE"
    HIERARCHICAL_DAWID_SKENE = "hierarchical Dawid\u2013Skene"


class BackupMode(StrEnum):
    """The values that BackupPlan.mode takes."""

    COPY_MEDIA = "CopyMedia"
    VERIFY_AGAIN = "VerifyAgain"
    BRING_PLACE_UP_TO_DATE = "BringPlaceUpToDate"


class BackupPlaceKind(StrEnum):
    """The values that BackupPlaceView.kind takes.

    The same values serve NewBackupPlace.kind and BackupPlace.kind.

    A backup place is a disk or cloud account the organisation owns, recorded with the coordinator
    who keeps it (D-862).
    """

    DISK = "disk"
    CLOUD_ACCOUNT = "cloud account"


class BackupPlaceProblemReason(StrEnum):
    """The values that get_backup_place_problem returns."""

    SAME_DISK_AS_LOCAL_STORE = "SameDiskAsLocalStore"
    IN_CLOUD_STORE_ACCOUNT = "InCloudStoreAccount"
    NOT_RECORDED_AS_ORGANISATION_PLACE = "NotRecordedAsOrganisationPlace"


class BatchFilter(StrEnum):
    """The values that list_offered_batches takes as filter."""

    ALL = "All"
    DAY = "Day"
    NIGHT = "Night"
    WITH_PROPOSALS = "WithProposals"
    WITHOUT_PROPOSALS = "WithoutProposals"


class BatchKind(StrEnum):
    """The values that BatchSummary.kind takes.

    The same values serve BatchToDistribute.kind, PartitionScope.kind, ProposedBatch.kind and the
    argument kind of get_last_batch_size.
    """

    ANNOTATION = "Annotation"
    REVIEW = "Review"


class BatchState(StrEnum):
    """The values that BatchSummary.state takes.

    The same values serve Batch.state.

    A batch frees each sequence once it is complete; a batch is open until complete, cancelled or
    deleted (D-494). A batch people worked on is cancelled with a reason, never deleted; its answers
    stay and count (D-347). Review batches do not overlap; a split or merge ends the batches it came
    from, as deleted (D-517).
    """

    OPEN = "Open"
    COMPLETE = "Complete"
    CANCELLED = "Cancelled"
    DELETED = "Deleted"


class BlockReason(StrEnum):
    """The values that RestoreOutcome.undo_blocked_by takes."""

    PERIOD_WITHOUT_WORK_RECORDED = "PeriodWithoutWorkRecorded"


class BoxChangeKind(StrEnum):
    """The values that BoxChange.change takes."""

    APPEAR = "Appear"
    DISAPPEAR = "Disappear"
    MOVE = "Move"


class BoxLeftOutReason(StrEnum):
    """The values that BoxLeftOut.reason takes."""

    BOXES_ON_DIFFERENT_PHOTOS = "BoxesOnDifferentPhotos"
    BOXED_BY_ONE_PERSON = "BoxedByOnePerson"


class BoxOrigin(StrEnum):
    """The values that BoxSummary.origin takes.

    The same values serve BoxView.origin.
    """

    PROPOSED_BY_DETECTOR = "ProposedByDetector"
    PLACED_BY_PERSON = "PlacedByPerson"
    FILLED_BY_PACHA = "FilledByPacha"


class CalibratedValue(StrEnum):
    """The values that ValueChange.value takes."""

    RELIABILITY = "Reliability"
    BOX_WEIGHT = "BoxWeight"
    BEHAVIOUR_SPAN_WEIGHT = "BehaviourSpanWeight"


class CameraEventKind(StrEnum):
    """The values that CameraEventRecord.kind takes.

    The same values serve CameraEventView.kind, UndoPreview.event_kind, the result of
    list_possible_camera_events and CameraEvent.kind.

    The camera keeps five states and gains events; a coordinator may undo the last event, which
    records a correcting event (D-612). A camera has an optional owner from a list; a camera
    returned to its owner is withdrawn from use with that reason (D-616). Undoing an event that
    ended a deployment reopens that deployment; an undo cannot itself be undone (D-624).

    The state machine records whether a camera not found was lost or stolen (D-910).
    """

    REGISTERED = "registered"
    RETRIEVED_AND_WORKING = "retrieved and working"
    RETRIEVED_AND_FAILED = "retrieved and failed"
    NOT_FOUND_AT_A_VISIT = "not found at a visit"
    LOST = "lost"
    STOLEN = "stolen"
    FAILS_A_CHECK_BEFORE_GOING_OUT = "fails a check before going out"
    REPAIRED = "repaired"
    WRITTEN_OFF = "written off"
    WITHDRAWN_FROM_USE = "withdrawn from use"
    RECOVERED = "recovered"
    RECOVERED_DAMAGED = "recovered damaged"
    CORRECTION = "correction"


class CameraListKind(StrEnum):
    """The values that get_close_recorded_name takes as kind."""

    MAKE = "Make"
    MODEL = "Model"
    OWNER = "Owner"


class CameraMetadataField(StrEnum):
    """The values that MetadataWarning.field takes."""

    MAKE = "Make"
    MODEL = "Model"
    SERIAL_NUMBER = "SerialNumber"


class CameraState(StrEnum):
    """The values that CameraProfile.state takes.

    The same values serve CameraStatus.state, CameraSummary.state, DeploymentDetail.camera_state,
    ResultChangePreview.new_state and 3 more.

    The camera keeps five states and gains events; a coordinator may undo the last event, which
    records a correcting event (D-612). Spanish names of camera states and retrieval events:
    Registrada, Desplegada, Dañada, Perdida, De baja (D-621).

    Spanish: Registrada, Desplegada, Dañada, Perdida, De baja.
    """

    REGISTERED = "Registered"
    DEPLOYED = "Deployed"
    FAULTY = "Faulty"
    LOST = "Lost"
    RETIRED = "Retired"


class CardProblem(StrEnum):
    """The values that CardReadingProblem.reason takes.

    The same values serve the argument problem of record_card_problem and CardFailure.kind.

    A lost or unreadable card's nights are worked without data and leave the effort; only that
    card's period does (D-668).
    """

    LOST = "lost"
    UNREADABLE = "unreadable"


class CategoryAction(StrEnum):
    """The values that CategoryDecision.action takes.

    The same values serve DatasetCategoryProposal.proposed_action.

    A category with fewer than 150 training crops brings a proposed fix; 150 is a setting of the
    organisation (D-526).

    The three fixes of UC-08 V2.1 (D-526). The cap itself is DatasetVersion.trainingCropCap.
    """

    MERGE_INTO_COARSER_RANK = "merge into coarser rank"
    DROP = "drop"
    CAP_TRAINING_CROPS = "cap training crops"


class CategoryMark(StrEnum):
    """The values that CategoryReading.marks takes."""

    TOO_FEW_TO_SCORE = "TooFewToScore"
    TOO_FEW_DATA = "TooFewData"
    NOT_TESTED_AT_NEW_PLACE = "NotTestedAtNewPlace"
    NO_FIGURE = "NoFigure"


class CategoryWarning(StrEnum):
    """The values that CategoryPreview.warnings takes."""

    FEW_FRAMES = "FewFrames"
    FEW_TRACKS = "FewTracks"
    FEW_STATIONS = "FewStations"
    TOO_FEW_TEST_TRACKS_TO_SCORE = "TooFewTestTracksToScore"
    BELOW_F1_TEST_MINIMUM = "BelowF1TestMinimum"
    NOT_TESTED_AT_NEW_PLACE = "NotTestedAtNewPlace"
    FEW_TRAINING_CROPS = "FewTrainingCrops"


class ChangeKind(StrEnum):
    """The values that BatchChange.kind takes."""

    SPLIT = "Split"
    MERGE = "Merge"
    MOVE = "Move"
    TAKE_OUT = "TakeOut"


class CheckpointRefusalReason(StrEnum):
    """The values that CheckpointRefusal.checkpoint_refusal_reason takes."""

    CANCELLED_MORE_THAN_SEVEN_DAYS_AGO = "CancelledMoreThanSevenDaysAgo"
    TRAINED_ON_ANOTHER_COMPUTER_OR_HPC = "TrainedOnAnotherComputerOrHpc"
    CHECKPOINT_DAMAGED = "CheckpointDamaged"


class ClientAudience(StrEnum):
    """The values that AudienceOption.audience takes.

    The same values serve ClientInForce.audience, StorageClient.audience and the argument audience
    of list_client_guide_steps.
    """

    INTERNAL = "Internal"
    EXTERNAL = "External"


class ClientProblem(StrEnum):
    """The values that ClientCheck.problems takes."""

    CLIENT_NOT_PUBLISHED = "ClientNotPublished"
    PROGRAM_INTERFACE_NOT_SWITCHED_ON = "ProgramInterfaceNotSwitchedOn"
    CLIENT_NOT_RECOGNISED = "ClientNotRecognised"


class ClosureReason(StrEnum):
    """The values that Notice.reason takes."""

    REPLACED = "Replaced"
    CANCELLED = "Cancelled"
    HANDED_BACK_ELSEWHERE = "HandedBackElsewhere"


class ConfidenceBand(StrEnum):
    """The values that PartitionFilters.confidence_band takes."""

    SURE = "Sure"
    UNSURE = "Unsure"
    VERY_UNSURE = "VeryUnsure"
    WITHOUT_PROPOSAL = "WithoutProposal"


class ConfigurationProblemKind(StrEnum):
    """The values that ConfigurationProblem.problem takes."""

    DETECTOR_BASE_FOR_SPECIES_MODEL = "DetectorBaseForSpeciesModel"
    ARCHITECTURE_NOT_SHIPPED = "ArchitectureNotShipped"
    SETTING_OUT_OF_RANGE = "SettingOutOfRange"
    CHECKPOINT_SETTING_CHANGED = "CheckpointSettingChanged"


class ConflictFixKind(StrEnum):
    """The values that ConflictFix.kind takes."""

    ANOTHER_IDENTIFIER = "AnotherIdentifier"


class ConnectionFailure(StrEnum):
    """The values that EpicollectConnectionView.failure takes."""

    ACCESS_REFUSED = "AccessRefused"
    UNREACHABLE = "Unreachable"


class ContributorKind(StrEnum):
    """The values that ContributorEntry.typed_kind takes.

    The same values serve ContributorView.kind and Contributor.kind.

    A survey's area is derived from its deployments' places; contributors are members chosen or
    people and institutions typed (D-607).
    """

    PERSON = "person"
    INSTITUTION = "institution"


class ControlPhotoSource(StrEnum):
    """The values that ControlPhotoOffer.source takes.

    The same values serve ControlPhoto.source.

    No observation type beyond Camtrap DP's four; media showing the team at the camera get the mark
    camera setup (D-421). Each visit keeps its standard answers, cards out and in, control photos
    and Epicollect id; free text as written (D-650). A visit may say that its clock was wrong and
    what it showed; otherwise the arrival photo measures the clock's error (D-1036).

    The arrival photo is the last file the camera recorded before the visit's control photo
    (D-1036); in the two cases D-1036 left open, it is the card's last file when the control photos
    came from a phone, and the last file before the clock-correction jump otherwise (D-1094).
    """

    VISIT_ENTRY = "VisitEntry"
    MARKED_CAMERA_SETUP = "MarkedCameraSetup"
    PICKED_FROM_CARD = "PickedFromCard"
    ARRIVAL_PHOTO = "ArrivalPhoto"


class CoordinateProblemKind(StrEnum):
    """The values that CoordinateProblem.kind takes."""

    MISSING = "Missing"
    INVALID = "Invalid"
    FAR_FROM_OTHER_DEPLOYMENTS = "FarFromOtherDeployments"


class CopyProblem(StrEnum):
    """The values that FileToCopy.problem takes."""

    FAILED_CHECK = "FailedCheck"
    NEVER_COPIED = "NeverCopied"


class CorrectionGrouping(StrEnum):
    """The values that CorrectionGroup.grouping takes.

    The same values serve the argument grouping of list_correction_groups.
    """

    SURVEY = "Survey"
    DEPLOYMENT = "Deployment"


class Covariate(StrEnum):
    """The values that AnalysisInputsRequest.covariates takes.

    The same values serve RInputsRequest.covariates.
    """

    HABITAT = "Habitat"
    ALTITUDE = "Altitude"
    ALTITUDE_BAND = "AltitudeBand"


class CrashCause(StrEnum):
    """The values that RepeatedCrash.likely_causes takes."""

    GRAPHICS_CARD_DRIVER = "GraphicsCardDriver"
    BATCH_STRAINS_CARD_MEMORY = "BatchStrainsCardMemory"


class CriterionKind(StrEnum):
    """The values that RankingCriterion.kind takes."""

    MODEL_UNCERTAINTY = "ModelUncertainty"
    SPECIES_OF_INTEREST = "SpeciesOfInterest"
    DEPLOYMENT = "Deployment"


class CutKind(StrEnum):
    """The values that PartialMark.cut_by takes."""

    SURVEY = "Survey"
    PERIOD = "Period"


class DateConflictKind(StrEnum):
    """The values that DateConflict.kind takes."""

    END_BEFORE_START = "EndBeforeStart"
    DATE_IN_FUTURE = "DateInFuture"
    OVERLAPS_OTHER_DEPLOYMENT = "OverlapsOtherDeployment"
    VISIT_BEFORE_PLACEMENT = "VisitBeforePlacement"
    VISIT_AFTER_END = "VisitAfterEnd"


class DayMark(StrEnum):
    """The values that OperationDay.mark takes."""

    WORKING = "Working"
    FAILED = "Failed"
    WORKED_WITHOUT_DATA = "WorkedWithoutData"
    TIME_UNRECOVERABLE = "TimeUnrecoverable"
    NOT_DEPLOYED = "NotDeployed"


class DayOrNight(StrEnum):
    """The values that PartitionFilters.day_or_night takes."""

    DAY = "Day"
    NIGHT = "Night"


class DeletedEntryAction(StrEnum):
    """The values that DeletedEntrySuggestion.suggestion takes."""

    DELETE_VISIT = "DeleteVisit"
    KEEP_VISIT = "KeepVisit"


class DeletionBlocker(StrEnum):
    """The values that DatasetVersionReport.deletion_blockers takes."""

    TRAINING_RUN_NAMES_VERSION = "TrainingRunNamesVersion"
    EVALUATION_RESTS_ON_VERSION = "EvaluationRestsOnVersion"
    MODEL_DECLARES_VERSION = "ModelDeclaresVersion"
    ANOTHER_VERSION_EXTENDS_IT = "AnotherVersionExtendsIt"


class DeletionReach(StrEnum):
    """The values that BoxDeletion.reach takes."""

    ONE_FRAME = "OneFrame"
    FROM_FRAME_ON = "FromFrameOn"
    STRETCH = "Stretch"
    WHOLE_ANIMAL = "WholeAnimal"


class DeletionState(StrEnum):
    """The values that WeightsDeletion.state takes."""

    WAITING_FOR_STAMPS = "WaitingForStamps"
    WEIGHTS_RETIRED = "WeightsRetired"
    FILE_DELETED_FOR_GOOD = "FileDeletedForGood"
    REFUSED = "Refused"


class DeploymentMark(StrEnum):
    """The values that MapDeployment.mark takes."""

    DETECTED = "Detected"
    OPERATED_WITH_NO_DETECTION = "OperatedWithNoDetection"
    WITHOUT_EFFORT = "WithoutEffort"


class DeploymentState(StrEnum):
    """The values that CardImportResult.deployment_state takes.

    The same values serve CardVisit.deployment_state, DeploymentBackupResult.state,
    DeploymentDetail.state, DeploymentFigures.state and 5 more.

    A card from a revision leaves its deployment Active; one from a retrieval makes the ended
    deployment Ingested (D-679). A card can be backed up once imported; a deployment becomes
    Archived when its last card is backed up (D-863). The act is «Liberar espacio»; its media are
    «sin copia local»; the state Archived keeps its name (D-969).
    """

    ACTIVE = "Active"
    ENDED = "Ended"
    INGESTED = "Ingested"
    ARCHIVED = "Archived"


class DeploymentWarning(StrEnum):
    """The values that DeploymentChange.acknowledged_warnings takes.

    The same values serve NewDeployment.acknowledged_warnings.
    """

    FAR_COORDINATES = "FarCoordinates"
    DATES_OUTSIDE_SURVEY_PERIODS = "DatesOutsideSurveyPeriods"
    SURVEY_TRAP_NIGHTS_CHANGE = "SurveyTrapNightsChange"


class DestinationProblemKind(StrEnum):
    """The values that DestinationProblem.problem takes."""

    NOT_CONNECTED = "NotConnected"
    LACKS_ROOM = "LacksRoom"


class DestructiveEffect(StrEnum):
    """The values that AnonymisationWarning.effects takes."""

    NAME_AND_CONTACT_ERASED = "NameAndContactErased"
    STORAGE_KEEPS_UPLOADING_ACCOUNT = "StorageKeepsUploadingAccount"
    OTHER_ORGANISATIONS_KEEP_NAME = "OtherOrganisationsKeepName"
    RETURNS_AS_NEW_PERSON = "ReturnsAsNewPerson"
    COMPUTER_COPIES_REMAIN = "ComputerCopiesRemain"
    BACKUPS_KEEP_PERSON_FILES = "BackupsKeepPersonFiles"
    CANNOT_BE_UNDONE = "CannotBeUndone"


class Direction(StrEnum):
    """The values that get_adjacent_doubtful_field takes as direction."""

    PREVIOUS = "Previous"
    NEXT = "Next"


class DiscardSuggestion(StrEnum):
    """The values that FieldAgreement.suggestion takes."""

    DISCARD = "Discard"
    KEEP = "Keep"
    CANNOT_JUDGE_YET = "CannotJudgeYet"


class DiskLockAdvice(StrEnum):
    """The values that get_disk_lock_advice returns."""

    BIT_LOCKER = "BitLocker"
    DEVICE_ENCRYPTION = "DeviceEncryption"
    FILE_VAULT = "FileVault"
    LUKS = "Luks"
    """An encrypted LUKS volume, the lock of Linux. The catalog's list stops at the three locks
    that the use cases name, while the contract of get_disk_lock_advice names LUKS for Linux."""


class DiskLockState(StrEnum):
    """The values that FoundingSummary.disk_lock takes."""

    LOCKED = "Locked"
    NOT_LOCKED = "NotLocked"


class DoubtKind(StrEnum):
    """The values that ImportDoubt.kind takes."""

    NEW_STATION_FAR_FROM_NAME = "NewStationFarFromName"
    MISSING_RETRIEVAL = "MissingRetrieval"
    SAME_CAMERA_AT_TWO_PLACES = "SameCameraAtTwoPlaces"
    MOVE_TO_NEW_STATION = "MoveToNewStation"
    VISIT_WITHOUT_DEPLOYMENT = "VisitWithoutDeployment"
    PLACEMENT_NOT_IN_REGISTER = "PlacementNotInRegister"
    ENTRY_WITHOUT_CAMERA_LABEL = "EntryWithoutCameraLabel"
    SWAP_WITHOUT_CAMERA_BROUGHT = "SwapWithoutCameraBrought"
    UNRECOVERABLE_TIMES = "UnrecoverableTimes"


class DownloadFault(StrEnum):
    """The values that DownloadOutcome.download_fault takes."""

    DOWNLOAD_FAILED = "DownloadFailed"
    FILE_DAMAGED = "FileDamaged"


class EffortExclusionKind(StrEnum):
    """The values that EffortExclusion.kind takes."""

    PERIOD_WITHOUT_WORK = "PeriodWithoutWork"
    NIGHTS_WORKED_WITHOUT_DATA = "NightsWorkedWithoutData"
    UNRECOVERABLE_TIME = "UnrecoverableTime"


class EndCause(StrEnum):
    """The values that DeploymentDetail.end_cause takes.

    The same values serve Deployment.end_cause.

    A retrieval that finds the camera off ends the deployment and adds a period without work from
    the last known working moment (D-666). A camera found off and left in place keeps its
    deployment; a theft, loss or retrieval starts a new one (D-669). A camera not found, lost or
    stolen asks for its last date verified working; its deployment ends then (D-910).
    """

    RETRIEVED_AND_WORKING = "retrieved and working"
    RETRIEVED_AND_FAILED = "retrieved and failed"
    NOT_FOUND_AT_A_VISIT = "not found at a visit"
    LOST = "lost"
    STOLEN = "stolen"
    SWAPPED = "swapped"
    RELOCATED = "relocated"


class EpicollectConnectionState(StrEnum):
    """The values that EpicollectConnectionView.state takes."""

    CONNECTED = "Connected"
    DISCONNECTED = "Disconnected"


class ErasedItemKind(StrEnum):
    """The values that ErasedHeldItem.kind takes."""

    ERASED_FILE = "ErasedFile"
    ERASED_MESSAGE_TEXT = "ErasedMessageText"
    ERASED_PERSON_FILE = "ErasedPersonFile"


class ErasedMark(StrEnum):
    """The values that SkippedFile.erased_mark takes."""

    ERASED_WITH_DELETE_FILE = "ErasedWithDeleteFile"
    RECYCLE_BIN_EMPTIED = "RecycleBinEmptied"


class EvaluationDesign(StrEnum):
    """The values that DesignStatus.design takes.

    The same values serve EvaluationOverview.designs and EvaluationSummary.designs.
    """

    DESIGN_A = "DesignA"
    DESIGN_B = "DesignB"
    STRESS_TESTS = "StressTests"


class EvaluationLevel(StrEnum):
    """The values that LevelEstimate.level takes.

    The same values serve the argument level of get_evaluation_job_kit_offer, the argument level of
    list_unreadable_media, the argument level of record_hpc_evaluation, the argument level of
    start_evaluation and Evaluation.level.

    The practitioner picks design A, A and B, or A, B and the stress tests; the evaluation records
    which ran (D-827).
    """

    DESIGN_A_ALONE = "design A alone"
    DESIGNS_A_AND_B = "designs A and B"
    DESIGNS_A_AND_B_AND_THE_TWO_STRESS_TESTS = "designs A and B and the two stress tests"


class EvaluationReviewState(StrEnum):
    """The values that ReviewedEvaluation.state takes."""

    UNREVIEWED = "Unreviewed"
    REVIEWED = "Reviewed"


class EvaluationState(StrEnum):
    """The values that BlockingRun.state takes.

    The same values serve EvaluationOverview.state, EvaluationRow.state, EvaluationStatus.state,
    EvaluationSummary.state and 2 more.

    An evaluation waits in the queue on busy hardware, or goes to an HPC in a job kit (D-826).
    Stations shown by their part in the split; an interrupted evaluation continues; a cancelled one
    is discarded (D-828).
    """

    QUEUED = "Queued"
    RUNNING = "Running"
    OUT_ON_AN_HPC = "Out on an HPC"
    INTERRUPTED = "Interrupted"
    FINISHED = "Finished"
    FAILED = "Failed"


class EvaluationWarning(StrEnum):
    """The values that start_evaluation takes as accepted_warnings."""

    NO_TEST_AT_NEW_PLACE = "NoTestAtNewPlace"
    EVALUATION_ALREADY_EXISTS = "EvaluationAlreadyExists"
    STATIONS_NOT_UNSEEN = "StationsNotUnseen"
    NO_STATION_UNSEEN = "NoStationUnseen"


class EvidenceLevel(StrEnum):
    """The values that AnalysisFilters.evidence_level takes.

    The same values serve AnalysisInputFile.evidence_level, AnalysisInputsRequest.evidence_level,
    AnalysisResults.evidence_level, DatasetRequest.evidence_level and 14 more.

    Every field enters a dataset version on its own where it meets the evidence level; a
    species-dependent field only with the species (D-529). Analysis results are not stored; the
    evidence level is a parameter written into the report or package (D-204).

    On screen: «Donde varios coincidieron», «…y lo que revisó una experta», «Todo lo que alguien
    anotó», «Solo modelos». A dataset version never uses the last (I-60).
    """

    FINAL_FIELDS = "Final fields"
    FINAL_FIELDS_AND_EXPERT_ANSWERS = "Final fields and expert answers"
    EVERY_HUMAN_ANSWER = "every human answer"
    MODELS_ONLY = "models only"


class ExchangeOutcome(StrEnum):
    """The values that ExchangeStatus.outcome takes."""

    SUCCEEDED = "Succeeded"
    NOT_CONNECTED = "NotConnected"
    STOPPED_HALFWAY = "StoppedHalfway"
    STORE_REFUSED = "StoreRefused"
    STORE_FULL = "StoreFull"
    NEW_KEY_NEEDED = "NewKeyNeeded"


class ExclusionReason(StrEnum):
    """The values that ExcludedBatch.reason takes."""

    NOTHING_LEFT_TO_REVIEW = "NothingLeftToReview"
    BATCH_DELETED = "BatchDeleted"
    BATCH_CANCELLED = "BatchCancelled"
    BATCH_CHANGED = "BatchChanged"
    BATCH_BEING_CHANGED = "BatchBeingChanged"


class ExpertsCheckTrigger(StrEnum):
    """The values that ExpertsCheckSetting.triggers takes."""

    EXPERT_JOINS_OR_LEAVES = "ExpertJoinsOrLeaves"
    EVERY_CAMPAIGN = "EveryCampaign"


class ExportLeftOutReason(StrEnum):
    """The values that LeftOut.reason takes."""

    MEDIA_SHOWING_PEOPLE = "MediaShowingPeople"
    EXACT_COORDINATES = "ExactCoordinates"
    FIELD_BELOW_EVIDENCE_LEVEL = "FieldBelowEvidenceLevel"
    RESTRICTED_FIELD = "RestrictedField"
    MEDIUM_IN_PAPELERA_OR_ERASED = "MediumInPapeleraOrErased"
    NO_PERSON_ANSWER = "NoPersonAnswer"
    PERSON_OR_VEHICLE_IN_ANSWER_OR_PROPOSAL = "PersonOrVehicleInAnswerOrProposal"
    PROTECTED_STATION = "ProtectedStation"
    CLIP_SOUND = "ClipSound"
    UNCLASSIFIED_SEQUENCE = "UnclassifiedSequence"


class ExportPart(StrEnum):
    """The values that ExportedFolder.parts takes."""

    COCO_ANNOTATIONS = "CocoAnnotations"
    YOLO_DETECTOR_VIEW = "YoloDetectorView"
    CLASSIFIER_CROPS = "ClassifierCrops"
    MEGA_DETECTOR_RESULTS = "MegaDetectorResults"
    CROISSANT_METADATA = "CroissantMetadata"
    DATASHEET = "Datasheet"
    STATISTICS = "Statistics"
    CHECKSUMS = "Checksums"
    MANIFEST = "Manifest"
    SPLIT_ORDER_AND_CHECKS = "SplitOrderAndChecks"


class ExportProblemKind(StrEnum):
    """The values that ExportProblem.kind takes."""

    VALIDATION_ERROR = "ValidationError"
    METADATA_INCOMPLETE = "MetadataIncomplete"
    LICENCE_NOT_ACCEPTED = "LicenceNotAccepted"
    DESTINATION_LACKS_ROOM = "DestinationLacksRoom"
    EXPORT_STOPPED = "ExportStopped"
    CLOUD_STORE_UNREACHABLE = "CloudStoreUnreachable"
    EXACT_COORDINATE_FOUND = "ExactCoordinateFound"


class ExportPurpose(StrEnum):
    """The values that ExportRequest.purpose takes."""

    PUBLICATION = "Publication"
    INTERNAL = "Internal"


class F1DropStatus(StrEnum):
    """The values that AcceptanceReview.f1_drop_status takes."""

    JUDGED = "Judged"
    NOT_APPLICABLE = "NotApplicable"
    NOT_ENOUGH_EVIDENCE = "NotEnoughEvidence"


class FeasibilityKind(StrEnum):
    """The values that FeasibilityWarning.kind takes."""

    ANNOTATORS_CANNOT_FINISH_FIELDS = "AnnotatorsCannotFinishFields"
    SENSITIVE_SPECIES_CANNOT_FINISH = "SensitiveSpeciesCannotFinish"


class FieldKind(StrEnum):
    """The values that FieldToAnswer.kind takes.

    The same values serve ObservationFieldDraft.kind, ObservationFieldView.kind and
    ObservationField.kind.

    A field holds a list, one or several values per answer, or a number with unit, range and
    tolerance (D-803).

    PACHA gives each organisation one species field; the individual field exists only where it
    identifies individuals (I-50).
    """

    LIST_OF_VALUES = "list of values"
    NUMBER = "number"
    SPECIES = "species"
    INDIVIDUAL = "individual"


class FieldProgress(StrEnum):
    """The values that BatchProgress.field_progress takes.

    The same values serve FieldStatus.progress.
    """

    ANSWERED = "Answered"
    MISSING = "Missing"
    DONE = "Done"


class FieldReaders(StrEnum):
    """The values that AnswersToMove.to takes.

    The same values serve ObservationFieldView.readers, the argument readers of
    change_field_readers, the argument readers of get_answers_to_move, the argument readers of
    restrict_observation_field and ObservationField.readers.

    A coordinator can mark further fields restricted; their values are kept from everyone else;
    marking is signed configuration (D-360). For each restricted field the coordinators choose
    whether experts and specialists also see and answer it; agreeing answers set (D-955). A field
    kept to coordinators may go into batches of its own, offered only to coordinators (D-1021).
    """

    EVERY_MEMBER = "every member"
    COORDINATORS_ONLY = "coordinators only"
    COORDINATORS_EXPERTS_AND_SPECIALISTS = "coordinators, experts and specialists"


class FieldRefusalReason(StrEnum):
    """The values that AskableField.refusal takes."""

    FINAL_EVERYWHERE = "FinalEverywhere"
    RESTRICTED = "Restricted"


class FieldState(StrEnum):
    """The values that DoubtfulField.state takes.

    The same values serve FieldNeed.state, FieldOutcome.state, FieldStanding.state,
    FieldStateChange.state and 3 more.

    An observation is one person's answer; her newer answer makes it Superseded; a flag is a mark,
    not a state (D-241). Final belongs to one field of a sequence; a sequence is complete once every
    field its batch asks is Final (D-269).

    Spanish: Sin anotar, Abierta, Final.
    """

    UNANNOTATED = "Unannotated"
    OPEN = "Open"
    FINAL = "Final"


class FieldStateFilter(StrEnum):
    """The values that PartitionFilters.field_state takes."""

    ALREADY_FINAL = "AlreadyFinal"
    STILL_MISSING = "StillMissing"


class FileKind(StrEnum):
    """The values that AnalysisFile.kind takes."""

    PDF = "Pdf"
    SPREADSHEET = "Spreadsheet"


class FileProblem(StrEnum):
    """The values that FileView.problem takes."""

    OUTSIDE_DEPLOYMENT_PERIOD = "OutsideDeploymentPeriod"
    NO_READABLE_TIME = "NoReadableTime"
    FROM_ANOTHER_CAMERA = "FromAnotherCamera"


class FileState(StrEnum):
    """The values that AnimalView.file_state takes.

    The same values serve MediaView.state, MediumRecord.file_state, PhotoView.file_state,
    ReferencePhotoView.file_state and 6 more.

    Nobody answers from damaged media; a sequence whose medium still fails is set aside until the
    file is repaired (D-301). A medium with no copy left is marked lost with its reason; its record
    stays; its sequence is annotated incomplete or withdrawn (D-302). 'Borrar el archivo': the
    medium's record stays marked 'borrado' while the file leaves; 'retener' moves a file to the
    coordinators (D-956).

    Spanish marks on screen: «Papelera», «borrado», «retener».
    """

    AVAILABLE = "available"
    UNVERIFIED = "unverified"
    UNREADABLE = "unreadable"
    LOST = "lost"
    IN_THE_RECYCLE_BIN = "in the recycle bin"
    ERASED = "erased"
    RETAINED = "retained"


class FilesWithoutTimeChoice(StrEnum):
    """The values that CardImportConfirmation.files_without_time takes."""

    IMPORT_WITH_FILE_SYSTEM_DATE = "ImportWithFileSystemDate"
    LEAVE_OUT = "LeaveOut"


class FinalityCase(StrEnum):
    """The values that FinalityRequirement.case takes."""

    ORDINARY_SPECIES = "OrdinarySpecies"
    SENSITIVE_SPECIES_SPECIES_WITH_EXPERT = "SensitiveSpeciesSpeciesWithExpert"
    SENSITIVE_SPECIES_SPECIES_WITHOUT_EXPERT = "SensitiveSpeciesSpeciesWithoutExpert"
    SENSITIVE_SPECIES_COUNT_SEX_OR_LIFE_STAGE = "SensitiveSpeciesCountSexOrLifeStage"
    BLANK = "Blank"


class Flank(StrEnum):
    """The values that AnimalView.flank takes.

    The same values serve ViewFlank.flank, IndividualDetail.flanks_without_photo, PhotoUpload.flank,
    PhotoView.flank and 2 more.

    Individuals are identified (UC-48) and kept in a catalogue with code, marks, reference photos
    and sightings (UC-49).
    """

    LEFT = "left"
    RIGHT = "right"


class FolderKind(StrEnum):
    """The values that PersonDetail.shared_folders takes.

    The same values serve PersonInvitation.shared_folders, PersonRemoval.withdrawn_folders,
    RolePermissions.folders and the argument found_in of remove_misplaced_copy.
    """

    SHARED_FOLDER = "SharedFolder"
    COORDINATORS_FOLDER = "CoordinatorsFolder"
    THIRD_FOLDER = "ThirdFolder"


class FolderState(StrEnum):
    """The values that FolderCheck.state takes."""

    FREE = "Free"
    ORGANISATION_EXISTS = "OrganisationExists"
    NO_VALID_FOUNDING_RECORD = "NoValidFoundingRecord"


class FoundingField(StrEnum):
    """The values of the founding field, which nothing in the design types yet."""

    ORGANISATION_NAME = "OrganisationName"
    FULL_NAME = "FullName"
    DISPLAY_NAME = "DisplayName"


class FreeSpaceInterruption(StrEnum):
    """The values that FreeSpaceResult.interrupted_by takes."""

    COMPUTER_WENT_OFF = "ComputerWentOff"
    CONNECTION_DROPPED = "ConnectionDropped"


class GroundKind(StrEnum):
    """The values that RecommendationGround.kind takes."""

    CATEGORY_REACHES_ALERT_LINE = "CategoryReachesAlertLine"
    NEW_SPECIES_REACHES_MINIMUM_CROPS = "NewSpeciesReachesMinimumCrops"


class GroupingKind(StrEnum):
    """The values that GroupingCorrection.kind takes."""

    CAMERA = "Camera"
    STATION = "Station"
    CARD = "Card"


class GuidePartName(StrEnum):
    """The values that GuidePart.part takes."""

    MEDIA = "Media"
    TRACKS = "Tracks"
    MODEL_PROPOSALS = "ModelProposals"
    TIMELINE = "Timeline"
    ANSWER = "Answer"


class HandBackReason(StrEnum):
    """The values that HandBackEntry.reason takes.

    The same values serve HandBackPreview.reasons, the argument reason of hand_back_assignment and
    HandBack.reason.

    A hand-back carries one of six reasons; the reason 'other' needs a note; any reason may carry
    one (D-482). At a specialist's time limit PACHA hands her review assignment back, reason 'her
    time ran out'; no new state (D-511).
    """

    NO_TIME = "no time"
    TOO_HARD = "too hard"
    A_PROBLEM_WITH_THE_MEDIA = "a problem with the media"
    PACHA_TOO_SLOW_ON_HER_COMPUTER = "PACHA too slow on her computer"
    LEAVING_THE_PROJECT = "leaving the project"
    ANOTHER_REASON = "another reason"
    HER_TIME_RAN_OUT = "her time ran out"


class Hardware(StrEnum):
    """The values that HardwareNeed.hardware takes.

    The same values serve InferencePlan.hardware, TrainingRunCheck.hardware and
    TrainingRunSummary.hardware.
    """

    GPU = "Gpu"
    PROCESSOR = "Processor"
    HPC = "Hpc"


class HeavyTaskKind(StrEnum):
    """The values that HardwareHolder.task_kind takes."""

    TRAINING_RUN = "TrainingRun"
    EVALUATION = "Evaluation"
    INFERENCE_RUN = "InferenceRun"


class HistoryEvent(StrEnum):
    """The values that HistoryEntry.event takes."""

    CAMERA_TOOK_IT = "CameraTookIt"
    CARD_IMPORTED = "CardImported"
    MODEL_RAN = "ModelRan"
    ENTERED_BATCH = "EnteredBatch"
    ANSWER_ARRIVED = "AnswerArrived"
    ANNOTATOR_OPENED_REPLY = "AnnotatorOpenedReply"


class HoldingLostReason(StrEnum):
    """The values that FieldHolding.reason takes."""

    REPLACED = "Replaced"
    ASSIGNMENT_CANCELLED = "AssignmentCancelled"
    BATCH_CANCELLED = "BatchCancelled"
    HANDED_BACK = "HandedBack"
    FIELD_BECAME_FINAL = "FieldBecameFinal"
    DOUBT_DISCARDED = "DoubtDiscarded"
    ESCALATED_FROM_ANOTHER_COMPUTER = "EscalatedFromAnotherComputer"


# pylint: disable-next=redefined-builtin  # The design names this class.
class ImportWarning(StrEnum):  # noqa: A001 -- the design names this class.
    """The values that ModelImportDeclaration.accepted_warnings takes."""

    LICENCE_RESTRICTED = "LicenceRestricted"
    HARDWARE_LACKING = "HardwareLacking"


class IndividualAnswerKind(StrEnum):
    """The values that IndividualAnswer.kind takes."""

    CATALOGUE_INDIVIDUAL = "CatalogueIndividual"
    NEW_INDIVIDUAL = "NewIndividual"
    NOT_IDENTIFIABLE = "NotIdentifiable"


class IndividualState(StrEnum):
    """The values that CodeProposal.held_by takes.

    The same values serve IndividualStatus.state and Individual.state.

    The annotator proposes the individual and experts confirm it; the field becomes Final only after
    the species field (D-286). An expert can undo a merge of two individuals; both codes return and
    the merge stays in the history (D-1015).
    """

    PROPOSED = "Proposed"
    CONFIRMED = "Confirmed"
    MERGED = "Merged"
    DELETED = "Deleted"


class InferenceRunState(StrEnum):
    """The values that BlockingRun.state takes.

    The same values serve ImportedCard.model_run, InferenceRunRow.state, InferenceRunSummary.state
    and InferenceRun.state.

    The run after an import is named by its card; runs filter by what they covered; queued and
    interrupted states (D-856). Run inference covers deployments, a survey or batches; a busy
    computer queues the new run (D-394).
    """

    QUEUED = "Queued"
    RUNNING = "Running"
    WAITING_FOR_ROOM = "Waiting for room"
    OUT_ON_AN_HPC = "Out on an HPC"
    INTERRUPTED = "Interrupted"
    FINISHED = "Finished"
    FAILED = "Failed"


class InterfaceLanguage(StrEnum):
    """The values that LocalisedText.language takes.

    The same values serve ObservationFieldDraft.original_language, SignUpRequest.language,
    TextChange.language, ValueDraft.original_language and 3 more.

    PACHA starts in the computer's language, Spanish or English; she changes it later from her own
    record (D-775).
    """

    SPANISH = "Spanish"
    ENGLISH = "English"


class ItemWarning(StrEnum):
    """The values that PendingItem.warning takes."""

    CLIENT_PLACES_NEAR_LIMIT = "ClientPlacesNearLimit"
    CLIENT_FULL = "ClientFull"


class KeptReason(StrEnum):
    """The values that KeptFile.reason takes."""

    BACKUP_ON_LOST_PLACE = "BackupOnLostPlace"
    CLOUD_COPY_FAILS_FINGERPRINT = "CloudCopyFailsFingerprint"
    COULD_NOT_BE_REMOVED = "CouldNotBeRemoved"
    NO_CONNECTION = "NoConnection"


class KeyState(StrEnum):
    """The values that get_computer_key_state returns."""

    WAITING = "Waiting"
    COUNTERSIGNED = "Countersigned"
    REJECTED = "Rejected"


class KitRefusalReason(StrEnum):
    """The values that KitRefusal.reason takes."""

    ACCOUNT_OPENS_COORDINATORS_FOLDER = "AccountOpensCoordinatorsFolder"
    ACCOUNT_OPENS_THIRD_FOLDER = "AccountOpensThirdFolder"
    MODEL_FOR_LOCAL_USE_ONLY = "ModelForLocalUseOnly"


class LateActsChoice(StrEnum):
    """The values that decide_late_acts takes as choice."""

    COUNT = "Count"
    LEAVE = "Leave"


class LeftOutKind(StrEnum):
    """The values that EffortGap.kind takes."""

    PERIOD_WITHOUT_WORK = "PeriodWithoutWork"
    WORKED_WITHOUT_DATA = "WorkedWithoutData"
    PERIOD_RECORDED_BY_HAND = "PeriodRecordedByHand"
    TIME_UNRECOVERABLE = "TimeUnrecoverable"
    IN_RECYCLE_BIN_OR_ERASED = "InRecycleBinOrErased"


class LeftOutReason(StrEnum):
    """The values that LeftOutGroup.reason takes.

    The same values serve LeftOutMedium.reason.
    """

    SCOPE_HOLDS_NONE = "ScopeHoldsNone"
    FILTERS_LEAVE_OUT = "FiltersLeaveOut"
    HELD_BY_OPEN_BATCH = "HeldByOpenBatch"
    MEDIUM_UNVERIFIED_OR_UNREADABLE = "MediumUnverifiedOrUnreadable"
    EVERY_MEDIUM_IN_PAPELERA_OR_ERASED = "EveryMediumInPapeleraOrErased"
    WITHDRAWN = "Withdrawn"
    EVERY_FIELD_FINAL_OR_WAITING_FOR_EXPERTS = "EveryFieldFinalOrWaitingForExperts"
    RESTRICTED_FIELD_KEPT_TO_COORDINATORS = "RestrictedFieldKeptToCoordinators"
    ON_COORDINATORS_LIST = "OnCoordinatorsList"


class LevelOfMeasurement(StrEnum):
    """The values that FieldAlphaFigure.level_of_measurement takes.

    The same values serve ObservationField.level_of_measurement.

    Every field gets its own Krippendorff's alpha at its level of measurement (D-704). The life
    stage's alpha is ordinal: «Cría» before «Juvenil» before «Adulto» (D-793).
    """

    NOMINAL = "nominal"
    ORDINAL = "ordinal"
    RATIO = "ratio"


class LicenceRestriction(StrEnum):
    """The values that get_licence_restriction returns."""

    FORBIDS_REDISTRIBUTION = "ForbidsRedistribution"
    FORBIDS_COMMERCIAL_USE = "ForbidsCommercialUse"
    UNKNOWN = "Unknown"


class ListedApartReason(StrEnum):
    """The values that ListedApartSequence.reason takes."""

    MODELS_DISAGREE = "ModelsDisagree"
    BELOW_THRESHOLD = "BelowThreshold"
    CATEGORY_NOT_AUTOMATED = "CategoryNotAutomated"
    UNTESTED_MODEL = "UntestedModel"


class LostMediumSequenceDecision(StrEnum):
    """The values that mark_medium_lost takes as sequence_decision."""

    ANNOTATE_FROM_REMAINING_MEDIA = "AnnotateFromRemainingMedia"
    WITHDRAW_FROM_ANNOTATION = "WithdrawFromAnnotation"


class MapMetric(StrEnum):
    """The values that MetricMap.metric takes.

    The same values serve the argument metric of get_map_by_metric.
    """

    INDEPENDENT_DETECTIONS = "IndependentDetections"
    DETECTION_RATE_PER100_TRAP_NIGHTS = "DetectionRatePer100TrapNights"
    TRAP_NIGHTS = "TrapNights"
    RICHNESS = "Richness"
    PRESENCE = "Presence"
    INDIVIDUALS_IDENTIFIED = "IndividualsIdentified"
    HUMAN_AND_VEHICLE_RATE = "HumanAndVehicleRate"
    FIRST_AND_LAST_DETECTION = "FirstAndLastDetection"


class MatchKind(StrEnum):
    """The values that SearchMatch.kind takes."""

    SEQUENCE = "Sequence"
    BATCH = "Batch"
    CAMERA = "Camera"
    DEPLOYMENT = "Deployment"
    SURVEY = "Survey"
    PERSON = "Person"


class MediaContent(StrEnum):
    """The values that ExportRequest.media_content takes."""

    FILES = "Files"
    REFERENCES_ONLY = "ReferencesOnly"


class MediaExclusionReason(StrEnum):
    """The values that ExcludedMedium.reason takes.

    The mark «no público» is a record of its own: any person or vehicle answer or proposal sets it;
    coordinators lift it (D-883).

    UC-08 step 1 and D-883 for people; UC-08 E5.2 for a copy of a near-identical group.
    """

    SHOWS_PEOPLE = "shows people"
    NEAR_IDENTICAL_COPY = "near-identical copy"


class MediaFileStatus(StrEnum):
    """The values that MediaSummary.status takes."""

    NOT_ON_THIS_COMPUTER = "NotOnThisComputer"
    MISSING = "Missing"
    DAMAGED = "Damaged"
    IN_RECYCLE_BIN = "InRecycleBin"
    ERASED = "Erased"


class MediaInput(StrEnum):
    """The values that RecomputedProposal.input takes."""

    AS_TAKEN = "AsTaken"
    BRIGHTER_COPY = "BrighterCopy"


class MediaKind(StrEnum):
    """The values that MediaFile.kind takes.

    The same values serve MediaSummary.kind, MediaView.kind and Media.kind.

    Dictionary rows still and clip.
    """

    STILL = "still"
    CLIP = "clip"


class MediaProblem(StrEnum):
    """The values that UnreadableMedium.problem takes.

    The same values serve UnverifiedSequence.problem.
    """

    UNVERIFIED = "Unverified"
    UNREADABLE = "Unreadable"
    NOT_ON_THIS_COMPUTER = "NotOnThisComputer"
    MARKED_LOST = "MarkedLost"
    ERASED = "Erased"
    RETAINED = "Retained"


class MergeRefusalReason(StrEnum):
    """The values that MergeRefusal.reason takes."""

    DIFFERENT_SPECIES = "DifferentSpecies"
    TOGETHER_IN_ONE_SEQUENCE = "TogetherInOneSequence"


class MissingEvaluationReason(StrEnum):
    """The values that MissingEvaluationNotice.reason takes."""

    NO_EVALUATION = "NoEvaluation"
    NOT_FINISHED = "NotFinished"
    FAILED_OR_CANCELLED = "FailedOrCancelled"
    REVIEWED_NOT_WORTH_ACCEPTING = "ReviewedNotWorthAccepting"


class ModelKind(StrEnum):
    """The values that ModelImportDeclaration.model_kind takes.

    The same values serve RegisteredModelRow.model_kind.
    """

    DETECTOR = "Detector"
    CLASSIFIER = "Classifier"


class ModelState(StrEnum):
    """The values that AcceptedModelSummary.state takes.

    The same values serve ModelDecisionView.state, ModelRow.state, ModelStateNotice.state,
    ModelSummary.state and 3 more.

    Deploy the model becomes Set the current model; the state Active becomes Current; the replaced
    model becomes Superseded (D-206). An imported public model may be put in use before any test,
    marked 'sin probar'; it never labels anything by itself (D-851).
    """

    REGISTERED = "Registered"
    ACCEPTED = "Accepted"
    CURRENT = "Current"
    SUPERSEDED = "Superseded"
    REJECTED = "Rejected"


class ModelUseKind(StrEnum):
    """The values that ModelUseView.use_kind takes."""

    EVALUATION = "Evaluation"
    RUN = "Run"
    ACCEPTANCE = "Acceptance"
    CURRENT_MODEL_OF_JOB = "CurrentModelOfJob"
    DETECTOR_OF_CLASSIFIER = "DetectorOfClassifier"
    BASE_OF_CONFIGURED_RUN = "BaseOfConfiguredRun"


class ModelUseRole(StrEnum):
    """The values that PlannedModel.role takes.

    The same values serve RunModelUsed.role and ModelUse.role.

    An expert may set one comparison model beside the current species model; PACHA runs both on
    every sequence (D-306).

    named: an Accepted or Superseded model the actor named in place of the current model of its job
    (UC-33 V1).
    """

    CURRENT = "current"
    COMPARISON = "comparison"
    NAMED = "named"


class NoAlphaReason(StrEnum):
    """The values that FieldAlphaFigure.no_alpha_reason takes."""

    NO_SEQUENCE_WITH_TWO_PEOPLE = "NoSequenceWithTwoPeople"
    EVERY_ANSWER_GIVES_SAME_VALUE = "EveryAnswerGivesSameValue"
    NO_ANSWER_GIVES_VALUE = "NoAnswerGivesValue"


class NoProposalsReason(StrEnum):
    """The values that SequenceView.no_proposals_reason takes."""

    IMPORTED_BEFORE_AUTOMATIC_RUN = "ImportedBeforeAutomaticRun"
    RUN_NOT_FINISHED = "RunNotFinished"
    RUN_CANCELLED = "RunCancelled"
    WAITING_FOR_NEW_CURRENT_MODEL = "WaitingForNewCurrentModel"


class NotCountedReason(StrEnum):
    """The values that LateActsSummary.reason takes.

    The same values serve Answer.not_counted_reason.

    Every act is checked on arrival against the state then; a failed act stays in the history, not
    counted (D-370). A coordinator may discard a Complete assignment's answers for some fields or
    all, with her reason (D-967). Only answers that reached the cloud before a hand-back count;
    later ones stay, not counted, and a coordinator may count them (D-903).

    Every reason is derived; an arrival failure is judged at the cloud stamp (D-370).
    """

    ROLE_OR_ACCESS_ENDED = "role or access ended"
    ASSIGNMENT_CLOSED = "assignment closed"
    DISCARDED_BY_A_COORDINATOR = "discarded by a coordinator"
    FAILED_THE_CONSISTENCY_RULES = "failed the consistency rules"
    NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES = "named an individual of a corrected species"
    GIVEN_AFTER_HER_ANSWERS_CLOSED = "given after her answers closed"


class NothingToTrainOnReason(StrEnum):
    """The values that DatasetPreview.nothing_to_train_on takes."""

    ONLY_MODELS_ANALYSED_SCOPE = "OnlyModelsAnalysedScope"
    NO_FIELD_MEETS_EVIDENCE_LEVEL = "NoFieldMeetsEvidenceLevel"


class NoticeFilter(StrEnum):
    """The values that list_notices takes as filter."""

    UNREAD = "Unread"
    ALL = "All"


class NoticeKind(StrEnum):
    """The values that AssignmentNotice.kind takes.

    The same values serve Notice.kind.
    """

    COMPLETED = "Completed"
    REPLACED = "Replaced"
    BATCH_CANCELLED = "BatchCancelled"
    ASSIGNMENT_CANCELLED = "AssignmentCancelled"
    HANDED_BACK_ELSEWHERE = "HandedBackElsewhere"
    SEQUENCES_FREED = "SequencesFreed"
    FIELD_RESTRICTED = "FieldRestricted"
    COMPUTER_ADDED = "ComputerAdded"
    KEY_REGISTRATION_REFUSED = "KeyRegistrationRefused"
    BLANKING_ACT_MISSING = "BlankingActMissing"
    STORE_FULL = "StoreFull"
    ROOM_RUNNING_OUT = "RoomRunningOut"
    FIELD_REOPENED = "FieldReopened"
    RECORD_MISSING = "RecordMissing"
    MEDIA_DID_NOT_FIT = "MediaDidNotFit"
    RECORDS_KEPT_NOT_COUNTED = "RecordsKeptNotCounted"
    FOLDER_ACCESS = "FolderAccess"
    MEMBER_AWAITING_ROLE = "MemberAwaitingRole"
    STAMP_PENDING = "StampPending"
    CLOCK_OFF = "ClockOff"
    WITNESSES_APART = "WitnessesApart"
    RECORD_FILE_REJECTED = "RecordFileRejected"
    RECORD_FILE_MISSING = "RecordFileMissing"
    REUSED_IDENTIFIER = "ReusedIdentifier"
    COPY_REMOVED = "CopyRemoved"
    REVOKED_KEY_FILE = "RevokedKeyFile"
    RECORD_NOT_COUNTED = "RecordNotCounted"
    MEDIUM_MISSING_OR_ALTERED = "MediumMissingOrAltered"
    FILE_NAME_MISMATCH = "FileNameMismatch"
    MISPLACED_FILE = "MisplacedFile"
    UNIMPORTED_FILE = "UnimportedFile"
    BUNDLE_SET_ASIDE = "BundleSetAside"
    ITEMS_REMAINING = "ItemsRemaining"
    NO_COORDINATOR_SYNCHRONISED = "NoCoordinatorSynchronised"
    UPLOAD_FAILED = "UploadFailed"
    INDIVIDUAL_OF_ANOTHER_SPECIES = "IndividualOfAnotherSpecies"
    SPECIES_FIELD_OPEN = "SpeciesFieldOpen"
    TIME_LIMIT_PASSED = "TimeLimitPassed"
    CALIBRATION_AWAITS = "CalibrationAwaits"
    DOUBT_ANSWERED = "DoubtAnswered"
    BATCH_ASSIGNED = "BatchAssigned"
    MESSAGE_NAMES_YOU = "MessageNamesYou"
    THREAT_CATEGORY_PROPOSED = "ThreatCategoryProposed"
    THREAT_CATEGORY_REJECTED = "ThreatCategoryRejected"
    COMPUTER_REVOKED = "ComputerRevoked"


class NotReadableBecause(StrEnum):
    """The values that ReadingBarrier.reason takes."""

    ML_PRACTITIONER_NEVER_READS = "MlPractitionerNeverReads"
    ANNOTATOR_READS_ONLY_FLAGGED_FINAL_FIELD = "AnnotatorReadsOnlyFlaggedFinalField"
    SPECIALIST_NOT_ESCALATED_OR_NAMED = "SpecialistNotEscalatedOrNamed"
    RESTRICTED_FIELD_NOT_SEEN = "RestrictedFieldNotSeen"
    INACTIVE_OR_ACCESS_ENDED = "InactiveOrAccessEnded"


class NotUnseenReason(StrEnum):
    """The values that SeenStation.reason takes."""

    TRAINED_ON = "TrainedOn"
    CHOSE_EPOCH_ON = "ChoseEpochOn"
    MAY_HAVE_SEEN = "MayHaveSeen"


class PackageMark(StrEnum):
    """The values that ExportPreview.package_marks takes."""

    INTERNAL_PEOPLE = "InternalPeople"
    INTERNAL_EXACT_COORDINATES = "InternalExactCoordinates"


class PartitionCriterion(StrEnum):
    """The values that PartitionRequest.criterion takes."""

    BY_CARD = "ByCard"
    BY_STATION = "ByStation"
    AT_RANDOM = "AtRandom"
    BY_SPECIES_GROUP = "BySpeciesGroup"
    BY_SURVEY = "BySurvey"


class PartitionKind(StrEnum):
    """The values that list_uncarried_filters takes as partition_kind."""

    ANNOTATION_BATCHES = "AnnotationBatches"
    REVIEW_BATCHES = "ReviewBatches"


class PasswordReason(StrEnum):
    """The values that get_backup_password_reason returns."""

    FIRST_BACKUP_OF_ORGANISATION = "FirstBackupOfOrganisation"
    COORDINATOR_ROLE_REMOVED = "CoordinatorRoleRemoved"


class PendingItemKind(StrEnum):
    """The values that NextThing.kind takes.

    The same values serve PendingItem.kind.
    """

    BATCH_SEQUENCES_LEFT = "BatchSequencesLeft"
    ANSWER_TO_DOUBT = "AnswerToDoubt"
    REVIEW_BATCH_DOUBTS = "ReviewBatchDoubts"
    CORRECTION_ASKED = "CorrectionAsked"
    EVALUATION_AWAITING_DECISION = "EvaluationAwaitingDecision"
    MODEL_AWAITING_DECISION = "ModelAwaitingDecision"
    CONVERSATION_NAMING_HER = "ConversationNamingHer"
    SEQUENCES_TO_PRIORITISE = "SequencesToPrioritise"
    UNTESTED_MODEL_REMINDER = "UntestedModelReminder"
    ESCALATED_SEQUENCE = "EscalatedSequence"
    NAMED_REVIEW_BATCH = "NamedReviewBatch"
    ACCESS_ENDING = "AccessEnding"
    WORK_BY_STAGE = "WorkByStage"
    IDLE_ASSIGNMENT = "IdleAssignment"
    LATE_ACTS_GROUP = "LateActsGroup"
    REFUSED_ACTS = "RefusedActs"
    MEMBER_AWAITING_ROLE = "MemberAwaitingRole"
    FIELD_NEEDING_ANOTHER_EXPERT = "FieldNeedingAnotherExpert"
    CLIENT_PLACES_USED = "ClientPlacesUsed"
    FOUNDING_STEPS_LEFT = "FoundingStepsLeft"
    REGISTER_NOTES_YEARLY_LINE = "RegisterNotesYearlyLine"
    CLIENT_SECRET_RENEWAL = "ClientSecretRenewal"  # noqa: S105  # nosec B105 # Holds no secret.
    RUN_IN_PROGRESS = "RunInProgress"
    EVALUATION_FINISHED = "EvaluationFinished"
    PENDING_RETRAINING_REQUEST = "PendingRetrainingRequest"
    FAILED_RUN_OR_EVALUATION = "FailedRunOrEvaluation"
    INTERRUPTED_RUN_OR_EVALUATION = "InterruptedRunOrEvaluation"


class PeopleMediaChoice(StrEnum):
    """The values that DatasetRequest.people_media takes."""

    INCLUDE = "Include"
    LEAVE_OUT = "LeaveOut"


class PersonStatus(StrEnum):
    """The values that PersonChanges.status takes.

    The same values serve PersonDetail.status, PersonInvitation.status, PersonListItem.status, the
    argument status of get_people_listing and Person.status.

    Setting a person inactive withdraws her folders; her PACHA deletes the organisation's media on
    her computer (D-769).
    """

    ACTIVE = "Active"
    INACTIVE = "Inactive"


class PlaceKind(StrEnum):
    """The values that PlaceAdvice.kind takes.

    The same values serve StoragePlace.kind and the argument place_kind of get_place_advice.
    """

    OWN_DRIVE = "OwnDrive"
    SHARED_DRIVE = "SharedDrive"
    NETWORK_DRIVE_FOLDER = "NetworkDriveFolder"


class QuestionChange(StrEnum):
    """The values that ChangedQuestion.change takes."""

    NEW = "New"
    RENAMED = "Renamed"
    MISSING = "Missing"


class RankingExclusionReason(StrEnum):
    """The values that ExclusionCount.reason takes."""

    MEDIUM_UNVERIFIED_OR_UNREADABLE = "MediumUnverifiedOrUnreadable"
    WITHDRAWN_FROM_ANNOTATION = "WithdrawnFromAnnotation"
    EVERY_MEDIUM_IN_PAPELERA = "EveryMediumInPapelera"
    EVERY_MEDIUM_ERASED = "EveryMediumErased"
    EVERY_MEDIUM_RETAINED = "EveryMediumRetained"


class RankingMeasure(StrEnum):
    """The values that FieldComparison.ranked_by takes."""

    MACRO_F1 = "MacroF1"


class RateWarningKind(StrEnum):
    """The values that RateWarning.kind takes."""

    TOO_FEW_STATIONS_WITH_EFFORT = "TooFewStationsWithEffort"
    TOO_FEW_INDEPENDENT_DETECTIONS = "TooFewIndependentDetections"


class ReadBy(StrEnum):
    """The values that AssignmentFilter.read_by takes."""

    BATCH = "Batch"
    PERSON = "Person"


class RecommendationCriterion(StrEnum):
    """The values that BatchOffer.recommended_by takes."""

    HIGHEST_PRIORITY = "HighestPriority"
    BEST_KIND = "BestKind"
    SHORTEST_TIME = "ShortestTime"


class RecommendedVerdict(StrEnum):
    """The values that EvaluationDetail.recommended_verdict takes.

    The same values serve EvaluationRow.recommended_verdict, RecommendedVerdictReading.verdict,
    ReviewedEvaluationLine.recommended and Evaluation.recommended_verdict.

    PACHA's recommended verdict follows UC-25's targets at the unseen stations; the seen-unseen gap
    shows but never decides (D-830). Each target is judged on its 95% interval: passes, fails or
    'sin evidencia suficiente'; a third recommended verdict exists (D-838).

    On screen: «Vale la pena aceptarlo», «No vale la pena», «No hay evidencia suficiente» (D-083).
    """

    WORTH_ACCEPTING = "worth accepting"
    NOT_WORTH_ACCEPTING = "not worth accepting"
    NOT_ENOUGH_EVIDENCE = "not enough evidence"


class RefusalReason(StrEnum):
    """The values that RefusedField.reason takes.

    The same values serve RefusedPerson.reason.
    """

    PERSON_INACTIVE = "PersonInactive"
    ROLE_MISSING = "RoleMissing"
    ACCESS_ENDED = "AccessEnded"
    FIELD_NOT_VISIBLE = "FieldNotVisible"
    ALREADY_HOLDS_BATCH = "AlreadyHoldsBatch"
    NOTHING_LEFT_TO_ANSWER = "NothingLeftToAnswer"
    RULE_NEEDS_NO_MORE_PEOPLE = "RuleNeedsNoMorePeople"
    ALREADY_ANSWERED = "AlreadyAnswered"
    ALREADY_FLAGGED = "AlreadyFlagged"


class RefusedActReason(StrEnum):
    """The values that RefusedAct.reason takes."""

    KEY_REVOKED = "KeyRevoked"
    ACT_NOT_ALLOWED = "ActNotAllowed"
    UNREADABLE = "Unreadable"


class RegisterFileProblem(StrEnum):
    """The values that get_register_file_problem returns."""

    NOT_AN_EPICOLLECT_EXPORT = "NotAnEpicollectExport"
    EXCEL_MATRIX = "ExcelMatrix"
    DAMAGED = "Damaged"


class RegisterNotesAnswer(StrEnum):
    """The values that answer_register_notes_line takes as answer."""

    STILL_NEEDED = "StillNeeded"
    ERASE = "Erase"


class RegistrationOutcomeKind(StrEnum):
    """The values that RegistrationOutcome.outcome takes."""

    REGISTERED = "Registered"
    REFUSED = "Refused"
    RESTORE_PROPOSED = "RestoreProposed"
    LEFT_OUT = "LeftOut"


class ReopenCause(StrEnum):
    """The values that ReopenedFieldsReminder.cause takes."""

    ANSWERS_DISCARDED = "AnswersDiscarded"
    RULE_CHANGED = "RuleChanged"
    CALIBRATION = "Calibration"


class RequiredAccount(StrEnum):
    """The values that StorageFacts.required_account takes."""

    AZURE_ACCOUNT = "AzureAccount"


class RestartReason(StrEnum):
    """The values that BackgroundTask.restart_reason takes."""

    ANONYMISATION = "Anonymisation"
    ACCESS_CHANGED = "AccessChanged"
    ANSWER_BLANKED = "AnswerBlanked"
    FILE_ERASED = "FileErased"
    MESSAGE_ERASED = "MessageErased"
    PEOPLE_MEDIA_CHOICE_CHANGED = "PeopleMediaChoiceChanged"
    NOT_PUBLIC_MARK_CHANGED = "NotPublicMarkChanged"


class RestoreConflictKind(StrEnum):
    """The values that DeploymentRestoreConflict.kind takes.

    The same values serve RestoreConflict.conflict, RestoreFix.kind and SurveyRestoreConflict.kind.
    """

    IDENTIFIER_TAKEN = "IdentifierTaken"
    CAMERA_UNAVAILABLE = "CameraUnavailable"
    PERIOD_OVERLAP = "PeriodOverlap"
    NAME_TAKEN = "NameTaken"


class RetrainingState(StrEnum):
    """The values that RetrainingRequestSummary.state takes.

    The same values serve RetrainingRequest.state.

    A retraining request is a stored, signed record (who, when, summary, scope) with three states
    (D-845).

    On screen: «Pendiente», «Atendido», «Retirado» (D-083).
    """

    PENDING = "Pending"
    ANSWERED = "Answered"
    WITHDRAWN = "Withdrawn"


class RetrievalResult(StrEnum):
    """The values that DeploymentChange.retrieval_result takes.

    The same values serve RestoreFixes.retrieval_result, ResultChangePreview.new_result and the
    argument result of change_retrieval_result.
    """

    RETRIEVED_WORKING = "RetrievedWorking"
    RETRIEVED_FAILED = "RetrievedFailed"


class ReviewHolding(StrEnum):
    """The values that DoubtfulFieldLine.holding takes."""

    HELD_BY_OPEN_REVIEW_BATCH = "HeldByOpenReviewBatch"
    WAITING_OUTSIDE_BATCH = "WaitingOutsideBatch"
    NEEDS_ANOTHER_EXPERT = "NeedsAnotherExpert"


class ReviewReason(StrEnum):
    """The values that Doubt.reason takes.

    The same values serve DoubtedField.reason, DoubtfulField.reasons, DoubtfulFieldLine.reason,
    DoubtfulFieldView.reason and 4 more.

    A field reaches a review batch with one of its reasons, shown to the expert; 'Comprobación al
    azar' is one (D-734). A random 10% of Final sequences goes to an expert as a random check, and
    calibration learns from it (D-721). Once two annotators agree on a sensitive species' species,
    the field goes to the experts with reason 'Especie sensible' (D-944).

    The interface writes «Especie sensible» and «Comprobación al azar» (D-083).
    """

    FLAG = "flag"
    ANSWERS_DISAGREE = "answers disagree"
    DISPUTED_BLANK = "disputed blank"
    BLANK_DRAWN_FOR_THE_AUDIT = "blank drawn for the audit"
    DISAGREEMENT_OF_THE_AUDIT = "disagreement of the audit"
    INDIVIDUAL_TO_CONFIRM = "individual to confirm"
    SENSITIVE_SPECIES = "sensitive species"
    RANDOM_CHECK = "random check"
    DOUBTED_IN_AN_ANALYSIS = "doubted in an analysis"


class ReviewStatus(StrEnum):
    """The values that EvaluationFilter.review_status takes."""

    NOT_REVIEWED = "NotReviewed"
    REVIEWED = "Reviewed"


class RFormat(StrEnum):
    """The values that ExportFile.format takes."""

    UNMARKED = "Unmarked"
    SECR = "Secr"
    CAMTRAP_R = "CamtrapR"


class RInputsKind(StrEnum):
    """The values that RInputsRequest.kind takes."""

    DETECTION_HISTORIES = "DetectionHistories"
    CAPTURE_HISTORIES = "CaptureHistories"
    CAMTRAP_R_RECORD_TABLE = "CamtrapRRecordTable"


class Role(StrEnum):
    """The values that AnswerView.author_role takes.

    The same values serve AssignablePerson.roles, CommentPreview.readers, ConversationMessage.role,
    DatasetVersionReport.generated_by_role and 19 more.

    The person record stays in the domain; volunteer and expert are roles, neither states nor
    subtypes (D-199). The specialist is a role of a person; a volunteer is no longer listed as a
    role (D-397). Specialist: a person invited for hard cases, granted with an end date, answering
    escalated fields within a time limit (D-270).

    Volunteer is not a role (D-397).
    """

    ANNOTATOR = "annotator"
    EXPERT = "expert"
    SPECIALIST = "specialist"
    COORDINATOR = "coordinator"
    ML_PRACTITIONER = "ML practitioner"


class RunAct(StrEnum):
    """The values that InterruptedRunView.offered_acts takes."""

    RETRY = "Retry"
    RESUME_FROM_CHECKPOINT = "ResumeFromCheckpoint"
    START_NEW_RUN_WITH_OTHER_SETTINGS = "StartNewRunWithOtherSettings"
    END_RUN_FAILED = "EndRunFailed"


class RunDeletionReason(StrEnum):
    """The values that RunDeletionRefusal.deletion_reason takes."""

    NOT_FAILED = "NotFailed"
    CONTINUED_BY_LATER_RUN = "ContinuedByLaterRun"
    CONTINUATION_PENDING = "ContinuationPending"


class RunKind(StrEnum):
    """The values that BlockingRun.kind takes."""

    INFERENCE_RUN = "InferenceRun"
    EVALUATION = "Evaluation"
    TRAINING_RUN = "TrainingRun"
    CONFIGURED_TRAINING_RUN = "ConfiguredTrainingRun"


class RunPlaceKind(StrEnum):
    """The values that RunPlace.kind takes."""

    MEMBER_COMPUTER = "MemberComputer"
    HPC_JOB_KIT = "HpcJobKit"


class SamplingDesign(StrEnum):
    """The values that ExportedPackage.design takes.

    The same values serve PackagePreview.design, SurveyChanges.design, SurveyData.design,
    SurveyDetail.design and 2 more.

    Camtrap DP holds one sampling design per package; surveys of different designs give one package
    each (D-766).

    Camtrap DP values.
    """

    SIMPLE_RANDOM = "simpleRandom"
    SYSTEMATIC_RANDOM = "systematicRandom"
    CLUSTERED_RANDOM = "clusteredRandom"
    EXPERIMENTAL = "experimental"
    TARGETED = "targeted"
    OPPORTUNISTIC = "opportunistic"


class ScheduleFrequency(StrEnum):
    """The values that CalibrationSchedule.frequency takes."""

    NEVER = "Never"
    EVERY_WEEK = "EveryWeek"
    EVERY_MONTH = "EveryMonth"


class ScopeLevel(StrEnum):
    """The values that PartitionScope.level takes."""

    SURVEY = "Survey"
    STATIONS = "Stations"
    DEPLOYMENTS = "Deployments"
    PRIORITISED_SET = "PrioritisedSet"
    BATCHES = "Batches"


class SecurityAct(StrEnum):
    """The values that SecurityActRecord.act takes."""

    ROLE_REMOVED = "RoleRemoved"
    PERSON_SET_INACTIVE = "PersonSetInactive"
    COMPUTER_KEY_REVOKED = "ComputerKeyRevoked"


class SequenceMark(StrEnum):
    """The values that LostMediumView.sequence_mark takes."""

    INCOMPLETE = "Incomplete"
    WITHDRAWN = "Withdrawn"


class SequenceOrder(StrEnum):
    """The values that get_sequence_listing takes as order."""

    CAMERA_ORDER = "CameraOrder"
    MOST_RECENT_FIRST = "MostRecentFirst"
    MODEL_CONFIDENCE_LOWEST_FIRST = "ModelConfidenceLowestFirst"
    MOST_ANSWERS_MISSING_FIRST = "MostAnswersMissingFirst"


class SequenceState(StrEnum):
    """The values that SequenceStateCount.state takes."""

    UNANNOTATED = "Unannotated"
    OPEN = "Open"
    COMPLETE = "Complete"


class SequenceWhere(StrEnum):
    """The values that SequenceFilters.where takes."""

    IN_OPEN_ANNOTATION_BATCH = "InOpenAnnotationBatch"
    IN_NO_BATCH = "InNoBatch"
    WITH_DOUBTFUL_FIELDS = "WithDoubtfulFields"
    WITH_MEDIUM_UNVERIFIED = "WithMediumUnverified"


class Severity(StrEnum):
    """The values that BrokenRule.severity takes."""

    ERROR = "Error"
    WARNING = "Warning"


class SpeciesBasis(StrEnum):
    """The values that PartitionFilters.species_basis takes."""

    FINAL = "Final"
    PROPOSED = "Proposed"


class SplitCheck(StrEnum):
    """The values that FailedSplitCheck.check takes.

    The same values serve SplitPreview.checks_passed.
    """

    MINIMUM_HELD_BACK_STATIONS = "MinimumHeldBackStations"
    NO_STATION_OVER_HALF_OF_TEST_TRACKS = "NoStationOverHalfOfTestTracks"
    SPREAD_OVER_LOCALITIES_AND_HABITATS = "SpreadOverLocalitiesAndHabitats"
    EVERY_CATEGORY_AT_HELD_BACK_STATION = "EveryCategoryAtHeldBackStation"
    EACH_CATEGORY_IN_TWO_GROUPS = "EachCategoryInTwoGroups"


class SplitNoteKind(StrEnum):
    """The values that SplitNote.kind takes."""

    NO_FAIR_SPLIT = "NoFairSplit"
    CATEGORY_WITHOUT_HELD_BACK_STATION = "CategoryWithoutHeldBackStation"
    NO_AGREEMENT_FIGURE = "NoAgreementFigure"
    KEPT_SPLIT_FAILS_CHECK = "KeptSplitFailsCheck"
    FRESH_DRAW_NOT_COMPARABLE = "FreshDrawNotComparable"


class SplitPart(StrEnum):
    """The values that StationPart.part takes.

    The same values serve StationPartLine.part.
    """

    TAUGHT = "Taught"
    VALIDATION = "Validation"
    UNSEEN = "Unseen"
    SEEN_THROUGH_BASE = "SeenThroughBase"


class StageName(StrEnum):
    """The values that PreparationStage.stage takes."""

    DETECTOR = "Detector"
    TRACKER = "Tracker"
    SPECIES_MODEL = "SpeciesModel"
    BEHAVIOUR_MODEL = "BehaviourModel"
    SEX_MODEL = "SexModel"
    LIFE_STAGE_MODEL = "LifeStageModel"
    INDIVIDUAL_MODEL = "IndividualModel"


class StopReason(StrEnum):
    """The values that EvaluationSummary.stop_reason takes.

    The same values serve FailedRunView.stop_reason, InferenceRunSummary.stop_reason,
    InterruptedRunView.stop_reason and TrainingRunSummary.stop_reason.
    """

    CANCELLED = "Cancelled"
    CRASH_OR_SHUTDOWN = "CrashOrShutdown"
    CHECKPOINT_DAMAGED = "CheckpointDamaged"
    OUT_OF_GRAPHICS_MEMORY = "OutOfGraphicsMemory"
    MEDIA_NOT_ON_THIS_COMPUTER = "MediaNotOnThisComputer"
    MEDIA_MISSING_OR_CHANGED = "MediaMissingOrChanged"
    MEDIA_ERASED = "MediaErased"
    HPC_JOB_FAILED = "HpcJobFailed"
    CONTINUED_BY_NEW_RUN = "ContinuedByNewRun"
    WEIGHTS_DELETED = "WeightsDeleted"
    RESULTS_FAIL_CHECKSUMS = "ResultsFailChecksums"
    NO_ROOM_IN_LOCAL_STORE = "NoRoomInLocalStore"
    CANNOT_CONTINUE = "CannotContinue"
    TRAINING_PACK_NOT_DOWNLOADED = "TrainingPackNotDownloaded"


class StorageKind(StrEnum):
    """The values that ClientInForce.storage takes.

    The same values serve StorageAccess.storage, StorageFacts.storage, the argument storage of
    get_access_reach, the argument storage of get_client_check and 5 more.
    """

    GOOGLE_DRIVE = "GoogleDrive"
    ONE_DRIVE = "OneDrive"
    NETWORK_DRIVE = "NetworkDrive"


class StorageProblem(StrEnum):
    """The values that get_storage_problem returns."""

    FOLDERS_NOT_SHARED = "FoldersNotShared"
    SIGN_IN_EXPIRED = "SignInExpired"
    STORAGE_UNREACHABLE = "StorageUnreachable"


class StorageUnit(StrEnum):
    """The values that DiskSpace.unit takes."""

    MEGABYTE = "Megabyte"
    GIGABYTE = "Gigabyte"


class SuggestionReason(StrEnum):
    """The values that DeletedEntrySuggestion.reason takes."""

    REPEATED_BY_REGISTERED_VISIT = "RepeatedByRegisteredVisit"
    NOT_REPEATED_BY_ANY_VISIT = "NotRepeatedByAnyVisit"


class SurveyState(StrEnum):
    """The values that SurveyDetail.state takes.

    The same values serve the result of get_survey_state.
    """

    LIVE = "Live"
    DELETED = "Deleted"


class SynchronisationScope(StrEnum):
    """The values that synchronise takes as scope."""

    RECORDS_AND_MEDIA = "RecordsAndMedia"
    RECORDS_ONLY = "RecordsOnly"


class StoreWrites(StrEnum):
    """Whether the cloud store takes this computer's writes, as its last exchange found.

    The enforcement point of the local API reads it through Synchronisation and membership's
    view. While it is not ``Accepted``, the point refuses every command that the table of acts
    ``STORE_ACTS`` does not let through: answers, messages, the acts of the reserve and the acts
    without a record still save, and queries still answer (D-594, D-891).
    """

    ACCEPTED = "Accepted"
    RESERVE_ONLY = "ReserveOnly"
    """Only the reserve of room or of items is left, so the store counts as full (D-891)."""
    FULL = "Full"
    """The store refused a write for lack of room or of items (UC-10 E3, D-591)."""
    REFUSED = "Refused"
    """The store refuses this computer's writes (UC-10 E3, D-591)."""


class SynchronisationTrigger(StrEnum):
    """The values that synchronise takes as trigger."""

    REQUEST = "Request"
    CLOCK = "Clock"
    URGENT_ACT = "UrgentAct"
    CLOSING = "Closing"
    CONNECTION_RETURNED = "ConnectionReturned"


class TakeResult(StrEnum):
    """The values that get_take_result returns."""

    COUNTED = "Counted"
    ANOTHER_TAKE_CAME_FIRST = "AnotherTakeCameFirst"
    NEVER_REACHED_CLOUD_STORE = "NeverReachedCloudStore"


class TargetOutcome(StrEnum):
    """The values that TargetReading.outcome takes.

    The same values serve JudgedTarget.outcome.

    Each target is judged on its 95% interval: passes, fails or 'sin evidencia suficiente'; a third
    recommended verdict exists (D-838).

    On screen the third reads «sin evidencia suficiente» (D-838).
    """

    PASSES = "passes"
    FAILS = "fails"
    NOT_ENOUGH_EVIDENCE = "not enough evidence"


class TaskAction(StrEnum):
    """The values that BackgroundTask.offered takes."""

    CANCEL = "Cancel"
    RETRY = "Retry"
    DISMISS = "Dismiss"
    START_AGAIN = "StartAgain"


class TaskKind(StrEnum):
    """The values that BackgroundTask.kind takes."""

    IMPORT = "Import"
    ARCHIVE_IMPORT = "ArchiveImport"
    UPLOAD = "Upload"
    DOWNLOAD = "Download"
    SYNCHRONISATION = "Synchronisation"
    NOTARY_STAMP = "NotaryStamp"
    EPICOLLECT_FETCH = "EpicollectFetch"
    INFERENCE = "Inference"
    TRAINING = "Training"
    EVALUATION = "Evaluation"
    DATASET_GENERATION = "DatasetGeneration"
    EXPORT = "Export"
    BACKUP = "Backup"
    RECYCLE_BIN_EMPTYING = "RecycleBinEmptying"
    FILE_ERASURE = "FileErasure"
    MESSAGE_ERASURE = "MessageErasure"
    COPY_REMOVAL = "CopyRemoval"


class TaskState(StrEnum):
    """The values that BackgroundTask.state takes."""

    RUNNING = "Running"
    QUEUED = "Queued"
    WAITING_FOR_DAILY_LIMIT = "WaitingForDailyLimit"
    STOPPING = "Stopping"
    FINISHED = "Finished"
    FAILED = "Failed"
    INTERRUPTED = "Interrupted"
    CANCELLED = "Cancelled"


class TaxonRank(StrEnum):
    """The values that AcceptedRank.rank takes.

    The same values serve Answer.rank, AnswerView.rank, CategoryPreview.rank, ChoiceView.rank and 10
    more.

    The species field becomes Final at the finest rank the answers support; an answer counts at its
    rank and above (D-293). A coordinator sets each species group's accepted rank; a species field
    Final there or finer lets the sequence complete (D-294).
    """

    SPECIES = "species"
    GENUS = "genus"
    FAMILY = "family"
    ORDER = "order"
    CLASS = "class"


class TestsRan(StrEnum):
    """The values that EvaluationRow.tests_ran takes."""

    DESIGN_A = "DesignA"
    DESIGN_A_AND_B = "DesignAAndB"
    DESIGN_A_AND_B_WITH_STRESS_TESTS = "DesignAAndBWithStressTests"


class ThreatCategory(StrEnum):
    """The values that SpeciesThreat.iucn takes.

    The same values serve SpeciesThreat.national, ThreatCategoryProposalView.category,
    ThreatProposal.iucn_category, ThreatProposal.national_category and 5 more.

    A species the table lists as vulnerable or worse on the IUCN or Ecuador list stays sensitive;
    coordinators may add others (D-696). Data Deficient or Not Evaluated species are not sensitive
    by default; a coordinator may add them (D-1000).

    The IUCN Red List categories from the most threatened down, then the two with no assessment;
    PACHA reads the national list on the same scale. Vulnerable or worse marks a species sensitive
    by default.
    """

    EXTINCT = "Extinct"
    EXTINCT_IN_THE_WILD = "Extinct in the Wild"
    CRITICALLY_ENDANGERED = "Critically Endangered"
    ENDANGERED = "Endangered"
    VULNERABLE = "Vulnerable"
    NEAR_THREATENED = "Near Threatened"
    LEAST_CONCERN = "Least Concern"
    DATA_DEFICIENT = "Data Deficient"
    NOT_EVALUATED = "Not Evaluated"


class ThreatList(StrEnum):
    """The values that ThreatCategoryProposalView.threat_list takes.

    The same values serve ThreatCategoryProposal.threat_list.

    A species the table lists as vulnerable or worse on the IUCN or Ecuador list stays sensitive;
    coordinators may add others (D-696).
    """

    IUCN = "IUCN"
    NATIONAL = "national"


class ThresholdMark(StrEnum):
    """The values that CategoryProposal.mark takes."""

    UNCHECKED = "Unchecked"
    NOT_PROPOSED = "NotProposed"


class TimeGrouping(StrEnum):
    """The values that DetectionsOverTime.grouping takes.

    The same values serve the argument grouping of get_detections_over_time.
    """

    MONTH = "Month"
    HOUR_OF_DAY = "HourOfDay"


class TimestampIssueKind(StrEnum):
    """The values that FileTimestampIssue.issue takes."""

    CLOCK_DISAGREES_WITH_STILLS = "ClockDisagreesWithStills"
    NO_READABLE_TIME = "NoReadableTime"
    TIME_UNRECOVERABLE = "TimeUnrecoverable"


class TrackKind(StrEnum):
    """The values that AnalysisFilters.observation_types takes.

    The same values serve PartitionFilters.observation_type, TrackEdit.kind, TrackSummary.kind,
    TrackView.observation_type and Track.kind.

    The annotator labels tracks: each animal the detector finds and the tracker follows is one track
    in a sequence (D-288).
    """

    ANIMAL = "animal"
    PERSON = "person"
    VEHICLE = "vehicle"


class TrainingAnswer(StrEnum):
    """The values that DeclaredTraining.training_answer takes."""

    LEARNED_FROM_ORGANISATION_PHOTOS = "LearnedFromOrganisationPhotos"
    DID_NOT_LEARN = "DidNotLearn"
    NOBODY_KNOWS = "NobodyKnows"


class TrainingRunState(StrEnum):
    """The values that BlockingRun.state takes.

    The same values serve TrainingRunReport.state, TrainingRunSummary.state, UnfinishedRun.state,
    the argument states of list_training_runs and TrainingRun.state.

    A run stopped by something nobody chose waits Interrupted; 'Reintentar' continues it from its
    last good checkpoint (D-815). A cancelled run ends Failed 'cancelada' and keeps its last
    checkpoint seven days; a new run may start from it (D-816). An interrupted run leaves the
    hardware to the next queued run; once retried it queues behind the others (D-1022).
    """

    CONFIGURED = "Configured"
    QUEUED = "Queued"
    RUNNING = "Running"
    INTERRUPTED = "Interrupted"
    FINISHED = "Finished"
    FAILED = "Failed"


class TrainingSetting(StrEnum):
    """The values that ConfigurationProblem.setting takes."""

    DATASET_VERSION = "DatasetVersion"
    LEARNED_FIELDS = "LearnedFields"
    BASE_MODEL = "BaseModel"
    ARCHITECTURE = "Architecture"
    MODEL_SIZE = "ModelSize"
    INPUT_SIZE = "InputSize"


class UnappliedReason(StrEnum):
    """The values that UnappliedFilter.reason takes."""

    SURVEY_GONE = "SurveyGone"
    DEPLOYMENT_GONE = "DeploymentGone"
    INDIVIDUAL_DELETED = "IndividualDeleted"
    FIELD_RESTRICTED = "FieldRestricted"


class UndoRefusalReason(StrEnum):
    """The values that UndoRefusal.reason takes."""

    NEWER_DEPLOYMENT_HOLDS_MEDIA = "NewerDeploymentHoldsMedia"
    LATER_DEPLOYMENT = "LaterDeployment"


class UnfairSplitReason(StrEnum):
    """The values that UnfairSplitWarning.reason takes."""

    TOO_FEW_STATIONS_TO_HOLD_BACK = "TooFewStationsToHoldBack"
    ONE_STATION_HOLDS_EVERY_SEQUENCE = "OneStationHoldsEverySequence"


class UnreadableReason(StrEnum):
    """The values that UnreadableVideo.reason takes."""

    ENDS_BEFORE_LAST_FRAME = "EndsBeforeLastFrame"
    FORMAT_NOT_READ = "FormatNotRead"
    SOUND_ONLY = "SoundOnly"


class UntestedMark(StrEnum):
    """The values that CategoryCorrections.untested_mark takes."""

    UNCHECKED = "Unchecked"
    UNTESTED = "Untested"


class ValidationFailureReason(StrEnum):
    """The values that ValidationFailure.reason takes."""

    NOT_RUNNABLE_MODEL = "NotRunnableModel"
    CATEGORY_UNMAPPED = "CategoryUnmapped"


class ValidationMethod(StrEnum):
    """The values that MethodFigures.method takes.

    The same values serve MonthlyAccuracy.method.
    """

    RULE_IN_USE = "RuleInUse"
    PLAIN_MAJORITY = "PlainMajority"
    MACE = "Mace"
    HIERARCHICAL_DAWID_SKENE = "HierarchicalDawidSkene"


class ValueStatus(StrEnum):
    """The values that FieldValueView.status takes.

    The same values serve JobValue.status.
    """

    CURRENT = "Current"
    RETIRED = "Retired"


class VerdictValue(StrEnum):
    """The values that EvaluationOverview.verdict takes.

    The same values serve ExpertVerdict.verdict, ReviewedEvaluation.verdict,
    ReviewedEvaluationLine.verdict, VerdictRecord.verdict and 2 more.

    The first verdict to reach the cloud stays; PACHA tells other experts who is reviewing; nothing
    is blocked (D-832).

    On screen: «Vale la pena aceptarlo», «No vale la pena» (D-083).
    """

    WORTH_ACCEPTING = "worth accepting"
    NOT_WORTH_ACCEPTING = "not worth accepting"


class ViolationSeverity(StrEnum):
    """The values that RuleViolation.severity takes."""

    ERROR = "Error"
    WARNING = "Warning"


class VisitAction(StrEnum):
    """The values that CardVisit.action takes.

    The same values serve EntryOffer.action, NewVisit.action, VisitView.action, the argument action
    of get_existing_registration and Visit.action.

    The Visit is a concept: one field-team visit to a deployment; Visit-Deployment *:1, Visit-Camera
    *:1, swap camera *:0..1 (D-649). Visits may be recorded by hand (revision, retrieval, swap,
    relocation); the placement is a deployment's first visit (D-665).
    """

    PLACEMENT = "placement"
    REVISION = "revision"
    RETRIEVAL = "retrieval"
    SWAP = "swap"
    RELOCATION = "relocation"


class VisitAnswerKind(StrEnum):
    """The values that FormLists.proposed_questions takes.

    The same values serve QuestionMatch.meaning.
    """

    ACTION = "Action"
    DATE_AND_TIME = "DateAndTime"
    CAMERA_ON = "CameraOn"
    FIRST_PHOTO_DATE = "FirstPhotoDate"
    LAST_PHOTO_DATE = "LastPhotoDate"
    CARD_TAKEN_OUT = "CardTakenOut"
    CARD_PUT_IN = "CardPutIn"
    CAMERA = "Camera"
    CAMERA_BROUGHT = "CameraBrought"
    STATION_NAME = "StationName"
    ALTITUDE = "Altitude"
    GPS_READING = "GpsReading"
    PURPOSES = "Purposes"
    CARCASS = "Carcass"
    CARCASS_SUPPLIED = "CarcassSupplied"
    CARCASS_ANIMAL = "CarcassAnimal"
    CARCASS_WEIGHT = "CarcassWeight"
    CARCASS_STATE = "CarcassState"
    CONTROL_PHOTO = "ControlPhoto"
    CLOCK_FOUND_WRONG = "ClockFoundWrong"
    CAMERA_TIME_BEFORE_CORRECTION = "CameraTimeBeforeCorrection"


class WaitingReason(StrEnum):
    """The values that ArchiveCard.waiting_reason takes.

    The same values serve WaitingCard.reason.
    """

    CLOCK_FAILED = "ClockFailed"
    OTHER_CAMERA_FILES = "OtherCameraFiles"
    FILES_OUTSIDE_PERIOD = "FilesOutsidePeriod"


class WaitsFor(StrEnum):
    """The values that EscalatedField.waits_for takes."""

    NAMED_PERSON = "NamedPerson"
    NEXT_REVIEW_BATCH = "NextReviewBatch"
    COORDINATORS_LIST = "CoordinatorsList"


class WarningKind(StrEnum):
    """The values that AnalysisWarning.kind takes."""

    TOO_FEW_STATIONS_WITH_EFFORT = "TooFewStationsWithEffort"
    TOO_FEW_INDEPENDENT_DETECTIONS = "TooFewIndependentDetections"
    NAIVE_OCCUPANCY_UNDERESTIMATES = "NaiveOccupancyUnderestimates"


class WeekMeasure(StrEnum):
    """The values that WeekFigure.measure takes."""

    ANSWERS_GIVEN = "AnswersGiven"


class WithheldItem(StrEnum):
    """The values that AgreementReport.withheld takes."""

    DISAGREEING_SEQUENCES = "DisagreeingSequences"
    CONFUSED_PAIRS = "ConfusedPairs"
    VALUE_LINES = "ValueLines"


class RoleGrantState(StrEnum):
    """The values that RoleGrant.state takes.

    A specialist's account stays after the collaboration; her role expires at its end date; a
    coordinator may grant it again (D-278).
    """

    GRANTED = "Granted"
    EXPIRED = "Expired"
    WITHDRAWN = "Withdrawn"


class PeriodOrigin(StrEnum):
    """The values that PeriodWithoutWork.origin takes.

    A camera found off at a revision and left at the station keeps one deployment with a period
    without work (D-648). A retrieval that finds the camera off ends the deployment and adds a
    period without work from the last known working moment (D-666). Correcting a retrieval's result
    adds or removes the period without work a failed retrieval added (D-784).
    """

    FOUND_OFF_AT_A_REVISION = "found off at a revision"
    FAILED_RETRIEVAL = "failed retrieval"
    RECORDED_BY_HAND = "recorded by hand"


class CaptureMethod(StrEnum):
    """The values that CardMedium.capture_method takes.

    Each time-lapse photo is a sequence of its own, never joined with others (D-680).

    Camtrap DP values.
    """

    ACTIVITY_DETECTION = "activityDetection"
    TIME_LAPSE = "timeLapse"


class AnalysisUse(StrEnum):
    """The values that CardMedium.analysis_use takes.

    Nights a clock failure leaves unrebuildable stay out of the effort, marked 'hora no
    recuperable'; their media count for species seen (D-981). Media in 'Papelera' or marked
    'borrado' stop counting in analyses; a card's nights there leave the trap-nights (D-1009).
    """

    FULL = "full"
    SPECIES_SEEN_ONLY = "species seen only"
    NONE = "none"


class TrackOrigin(StrEnum):
    """The values that Track.origin takes.

    The annotator labels tracks: each animal the detector finds and the tracker follows is one track
    in a sequence (D-288). PACHA fills a track between an animal's boxes with a filling model
    (EdgeTAM); a box records how it was made (D-469).
    """

    DETECTED = "detected"
    DRAWN = "drawn"


class BoxKind(StrEnum):
    """The values that BoundingBox.kind takes.

    PACHA fills a track between an animal's boxes with a filling model (EdgeTAM); a box records how
    it was made (D-469). In a blind batch the box score compares only boxes people placed, never
    boxes the filling model added (D-798).

    Dictionary row kind of a box; a filled box becomes placed, so the kinds stay values
    (Object-Oriented Analysis and Design for Information Systems, §9.2).
    """

    PLACED = "placed"
    DETECTED = "detected"
    FILLED = "filled"


class ThreatCategoryProposalState(StrEnum):
    """The values that ThreatCategoryProposal.state takes.

    Threat categories and the list of sensitive species belong to the coordinators; an expert's
    species table only proposes (D-946).
    """

    PENDING = "Pending"
    ACCEPTED = "Accepted"
    REJECTED = "Rejected"


class ClassificationMethod(StrEnum):
    """The values that Observation.classification_method takes.

    Camtrap DP values.
    """

    HUMAN = "human"
    MACHINE = "machine"


class AnswerState(StrEnum):
    """The values that Answer.state takes.

    An observation is one person's answer; her newer answer makes it Superseded; a flag is a mark,
    not a state (D-241). An annotator may answer again in her open assignment; the earlier answer is
    Superseded and the field is counted again (D-419).

    Spanish: Vigente, Reemplazada.
    """

    CURRENT = "Current"
    SUPERSEDED = "Superseded"


class FeatureType(StrEnum):
    """The values that Deployment.feature_type takes.

    A visit's purposes are values of the deployment, sent as deploymentTags, never a survey; a
    carcass sets featureType and baitUse (D-655).

    Camtrap DP's featureType. Carcass is the one value PACHA derives; the standard's other values
    are copied from its schema when the code is written.
    """

    CARCASS = "carcass"


class FinalKind(StrEnum):
    """The values that FieldOfASequence.final_kind takes.

    An annotator's not visible is a value that counts; her unknown is a flag that sends the field to
    an expert (D-564). An expert's unknown is a vote; two experts' unknown make the field Final as
    unknown (D-748). Each answer keeps the role its author held when it arrived, for its weight and
    count; experts' unknown can close a field (D-914).

    A field is Final as unknown only by the experts' agreement.
    """

    VALUE = "value"
    NOT_VISIBLE = "not visible"
    UNKNOWN = "unknown"


class MembershipEnd(StrEnum):
    """The values that BatchMembership.freed_because takes.

    A batch frees each sequence once it is complete; a batch is open until complete, cancelled or
    deleted (D-494). Review batches do not overlap; a split or merge ends the batches it came from,
    as deleted (D-517). A sequence with a lost photo is annotated incomplete from the photos left,
    or withdrawn and never batched (D-537).
    """

    COMPLETE = "complete"
    MOVED_OUT_BY_A_COORDINATOR = "moved out by a coordinator"
    WITHDRAWN_FROM_ANNOTATION = "withdrawn from annotation"


class DeclaredPart(StrEnum):
    """The values that Model.declared_part takes.

    At import PACHA asks whether the model learned from the organisation's photos, which version and
    part; a mapping may change later (D-922).

    Asked at import when a model learned from the organisation's photos.
    """

    TRAINING_STATIONS = "training stations"
    ALL_STATIONS = "all stations"


class CalibrationFrequency(StrEnum):
    """The values that Schedule.frequency takes.

    A calibration is made by hand and changes nothing until a coordinator accepts it; the Clock, off
    by default, may prepare one (D-712).

    How often the Clock prepares a calibration (UC-47 V4).
    """

    EVERY_WEEK = "every week"
    EVERY_MONTH = "every month"


class BatchDifficulty(StrEnum):
    """The values that Batch.difficulty_override takes.

    The same values serve Batch.computed_difficulty.

    A batch shows its share of night media and its difficulty, easy, medium or hard, with the
    reasons behind it (D-328). Estimating a batch's difficulty never runs a model; it uses only what
    PACHA already stores (D-329).

    The estimate PACHA shows with every batch, which a coordinator may override (UC-06).
    """

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
