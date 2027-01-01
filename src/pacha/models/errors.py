"""The exceptions that the contracts of Models and datasets name.

Each exception keeps the contract's name, which the local API sends to the window with its status
code.
"""

from pacha.shared_kernel.errors import ContractError


class CategoryUnmapped(ContractError):
    """A category of the model has no value of the job mapped to it (UC-28 E1, UC-28 E5)."""


class CheckpointUnreadable(ContractError):
    """The run left no checkpoint this computer can read.

    The run was cancelled more than seven days ago or trained elsewhere, or the checkpoint is
    damaged (UC-29 E18, UC-29 E3.3, D-816).
    """


class ComparisonSettingChanged(ContractError):
    """Another expert set the comparison model first, and the first change stays.

    Sources: UC-26 E6, CE-5, D-832, D-841.
    """


class CurrentModelChanged(ContractError):
    """Another expert made another model current for the job first, and the first change stays.

    Sources: UC-26 E2, CE-5, D-832, D-841.
    """


class DatasetVersionInUse(ContractError):
    """Other work already rests on the dataset version.

    The work is a training run, an evaluation, a model's declared training or an extending version
    (UC-08 V1.1, D-216, D-527, D-922).
    """


class DatasetVersionNotYours(ContractError):
    """The person is neither the author of the dataset version nor a coordinator (UC-08 V1.1)."""


class DetectionThresholdChanged(ContractError):
    """Another expert set the detector's threshold first, and the first change stays.

    Sources: UC-26 E6, CE-5, D-832, D-841.
    """


class DetectorBoxesInUse(ContractError):
    """A current or accepted species model reads the boxes of this detector (UC-27 E6)."""


class DetectorBoxesNeverEvaluated(ContractError):
    """A current species model was never evaluated on the boxes of the new detector.

    Sources: UC-26 E5, D-920.
    """


class EvaluationAlreadyReviewed(ContractError):
    """Another expert's verdict on the evaluation reached the cloud store first.

    The first verdict stays (UC-24 E3, D-370, D-989).
    """


class EvaluationDeleted(ContractError):
    """The practitioner deleted the evaluation after another person chose it.

    Sources: UC-24 E4, UC-32 V1, UC-39 E2.
    """


class EvaluationMediaErased(ContractError):
    """Some media of the version were erased, so the version can no longer be evaluated.

    The records of those media are marked borrado (UC-32 E15).
    """


class EvaluationMediaMissing(ContractError):
    """Some media of the version are missing or changed, and no one erased them.

    The media are missing from the cloud store or no longer match their fingerprints (UC-32 E9,
    UC-10 E20).
    """


class EvaluationNotCancellable(ContractError):
    """The evaluation is no longer queued, running, interrupted or out on an HPC.

    Sources: UC-32 V2, the catalog's cancel_evaluation.
    """


class EvaluationNotFinished(ContractError):
    """The evaluation failed or has not finished, so it cannot be reviewed (UC-24 E1, UC-32)."""


class EvaluationReviewed(ContractError):
    """An expert reviewed the evaluation meanwhile, and a reviewed evaluation is never deleted.

    Sources: UC-32 E11, D-216.
    """


class EvidenceLevelModelsOnly(ContractError):
    """The request asks for the evidence level models only, which no dataset version takes.

    Sources: I-60, D-115, D-529.
    """


class HardwareHeld(ContractError):
    """Another heavy task holds the hardware of this computer, so the run cannot start at once.

    Sources: UC-29 E2, D-826.
    """


class InferenceRunNotCancellable(ContractError):
    """The inference run is no longer queued, running, interrupted or out on an HPC.

    Sources: UC-33 V3, the catalog's cancel_inference_run.
    """


class LineNameTaken(ContractError):
    """A line of dataset versions with this name already exists in the organisation.

    Sources: C75, Object-Oriented Analysis and Design for Information Systems, §12.7.1, UC-08
    main.4.
    """


class ModelAlreadyDecided(ContractError):
    """Another expert's decision on the model reached the cloud store first.

    The decision is an acceptance or a rejection, and the first decision stays (UC-25 E3, D-841,
    D-370).
    """


class ModelAlreadyRegistered(ContractError):
    """A model with this name, version and size is already registered (UC-28 E2, C13)."""


class ModelInUse(ContractError):
    """Other work still uses the model.

    The work is an evaluation, a run, an acceptance, a job's current model, a registered classifier
    or a configured training run (UC-28 E9, UC-29 V2.1).
    """


class ModelNotRunnable(ContractError):
    """The file is not a model that PACHA can run (UC-28 E1)."""


class ModelNotUsable(ContractError):
    """The model's state does not let it be put in use.

    The model is neither Accepted, nor Superseded with its weights, nor an imported public model
    that is Registered and never tested (UC-26 E1, D-851).
    """


class ModelStateKeepsWeights(ContractError):
    """The model is Registered, Accepted or Current, so it keeps its weights file.

    Sources: UC-27 E1, D-851, I-78.
    """


class ModelWeightsDeleted(ContractError):
    """The weights of a model of the run were deleted before the run started (UC-33 E12, UC-27)."""


class ModelWeightsInUse(ContractError):
    """A run still needs the model's weights.

    The run is a run of the model, or a configured training run that takes the model as its base
    (UC-27 E2).
    """


class NoEvaluationWorthAccepting(ContractError):
    """The model has no reviewed evaluation that is worth accepting (UC-25 E1, UC-32, UC-24)."""


class NoRoomForModelWeights(ContractError):
    """The local store lacks room for the model's weights (UC-28 E6)."""


class NoRoomForTrainingRun(ContractError):
    """The local store lacks room for the run.

    The run still has to receive media and needs room for its checkpoint (UC-29 E6).
    """


class NothingLeftToClassify(ContractError):
    """The run has nothing to propose for the selection.

    Every sequence already carries the usual result of every model of the run, or no medium can be
    read (UC-33 E9, UC-33 E7, D-835).
    """


class RetrainingRequestAlreadyPending(ContractError):
    """A retraining request is already pending, so the new scope belongs to it (UC-34 E2, D-845)."""


class RetrainingRequestNotPending(ContractError):
    """The retraining request is no longer pending.

    A dataset version answered the request, or a practitioner withdrew it (UC-34 V3, UC-34 E2,
    D-845).
    """


class RunsNotFinished(ContractError):
    """A selected run is not Finished, so no table of figures can be built (UC-31 E1, D-215)."""


class RunsOnDifferentVersions(ContractError):
    """The selected runs trained on different dataset versions.

    Figures from different versions cannot rank the runs (UC-31 E2, D-122, D-823).
    """


class RunsShareNoField(ContractError):
    """The selected runs share no learned field, so they answer different questions.

    Sources: UC-31 E3, D-122.
    """


class RunsWithoutValidation(ContractError):
    """The dataset version of the selected runs holds back no station.

    No validation therefore measured the runs (UC-31 E4).
    """


class SignerRoleNotAllowed(ContractError):
    """The person who signed the change holds no role that the setting needs.

    Sources: UC-25 V5.2, UC-25 V6.2, D-190.
    """


class ThresholdOutOfRange(ContractError):
    """The detection threshold lies below the lowest score the stored results keep, or above 1.

    Sources: UC-26 E7.
    """


class TrainingConfigurationInvalid(ContractError):
    """The training configuration is invalid.

    The configuration takes a detector as base of a species model, an architecture PACHA does not
    ship, a setting out of range, or a changed setting that the checkpoint fixes (UC-29 E1).
    """


class TrainingMediaErased(ContractError):
    """Some media the run reads were erased or moved into the coordinators' folder.

    An erased medium is marked borrado, and a moved one sits under retener (UC-29 E21).
    """


class TrainingMediaMissing(ContractError):
    """Some media the run reads are missing, changed or lost.

    The media are missing from the cloud store, no longer match their fingerprints, or were marked
    lost (UC-29 E11, UC-10 E20).
    """


class TrainingRunAlreadyStarted(ContractError):
    """The training run is no longer configured or queued, so it cannot be withdrawn.

    Sources: UC-29 V9, D-216.
    """


class TrainingRunNotCancellable(ContractError):
    """The training run is no longer queued, running, interrupted or out on an HPC.

    Sources: UC-29 V3.1, UC-29 V8.1.
    """


class TrainingRunNotDeletable(ContractError):
    """The training run cannot be deleted.

    The run is not Failed, a later run continued from its checkpoint, or a configured or queued run
    is to continue from it (UC-29 E15).
    """


class VersionHasNoTestStations(ContractError):
    """The model can never be accepted.

    The model was trained on a dataset version that holds back no station (UC-25 E4, UC-08 E3,
    D-659, I-45).
    """


class WeightsAlreadyDeleted(ContractError):
    """The weights are already deleted, or a deletion of them is waiting for stamps or a witness.

    Sources: UC-27 E3, UC-27 E5.
    """


class ModelSpeedUnknownError(RuntimeError):
    """This computer never timed a detector, so a plan cannot estimate its run yet (UC-33 main.2).

    A timing of the detector then waits or runs in the list of background work, and the person asks
    for the plan again once it ends. The local API answers 503 (D-836, D-1114).
    """
