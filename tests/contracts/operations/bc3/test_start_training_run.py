"""The contract tests of start_training_run, an operation of Models.

The ML practitioner starts the training run of the configuration on this computer, when the hardware
is free. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="start_training_run",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-29 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            (
                "The dataset version, every learned field, the base model and the run it continues "
                "all exist (UC-29 main.3, UC-29 V5.3)."
            ),
            ocl=(
                "datasetVersions[configuration.dataset_version]->notEmpty() and "
                "configuration.learned_fields->forAll(f | FieldView[f]->notEmpty()) and "
                "(configuration.base_model->notEmpty() implies "
                "models[configuration.base_model]->notEmpty()) and "
                "(configuration.continues->notEmpty() implies "
                "trainingRuns[configuration.continues]->notEmpty())"
            ),
            param="configuration",
        ),
        Clause.precondition(
            "P3",
            (
                "The configuration is valid: a detector is no base of a species model, PACHA ships "
                "the architecture, every setting is in range, and a continued run changes no "
                "setting its checkpoint fixes (UC-29 E1, I-77)."
            ),
            ocl="listConfigurationProblems(configuration)->isEmpty()",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "Every medium the run reads is on this computer and verified, and the local store "
                "has room for the media still to receive and for the checkpoint (UC-29 E5, UC-29 "
                "E6, UC-29 E11, UC-29 E21)."
            ),
            ocl=(
                "mediaReadable(configuration) and trainingRoom(configuration).free_room >= "
                "trainingRoom(configuration).media_size + "
                "trainingRoom(configuration).checkpoint_size"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.HardwareHeld,
            (
                "Another training run, evaluation or inference run holds the hardware of this "
                "computer (UC-29 E2, D-826, D-255)."
            ),
            ocl="hardwareHolder()->notEmpty() IMPLIES raise HardwareHeld",
        ),
        Clause.postcondition(
            "Q1",
            "A new training run exists.",
            ocl="new_run.new_instance_of(TrainingRun)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The run keeps the most epochs it may train.",
            ocl="new_run^set_maxEpochs(configuration.epochs)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The run keeps its learning rate.",
            ocl="new_run^set_learningRate(configuration.learning_rate)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The run keeps the size of its base model, or the size chosen for a run from scratch.",
            ocl=(
                "new_run^set_modelSize(if configuration.base_model->notEmpty() then "
                "models[configuration.base_model].modelSize else configuration.model_size endif)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The run keeps its input size.",
            ocl="new_run^set_inputSize(configuration.input_size)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The run keeps its training batch size.",
            ocl="new_run^set_batchSize(configuration.batch_size)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The run keeps the seed of its random draws.",
            ocl="new_run^set_seed(drawSeed(configuration))",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The run keeps the rule that draws its training tracks.",
            ocl="new_run^set_trackDrawRule(trackDrawRuleOf(configuration))",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The run keeps its patience.",
            ocl="new_run^set_patience(configuration.patience)",
            guard="configuration.patience <> 10",
        ),
        Clause.postcondition(
            "Q10",
            "A run from scratch keeps its architecture.",
            ocl="new_run^set_architecture(configuration.architecture)",
            guard="configuration.base_model->isEmpty() (I-77)",
        ),
        Clause.postcondition(
            "Q11",
            "The run names the dataset version it trains on.",
            ocl="new_run^add_datasetVersion(datasetVersions[configuration.dataset_version])",
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The run names the person who started it.",
            ocl="new_run^add_startedBy(ml_practitioner)",
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The run names the fields the model will learn.",
            ocl="new_run^add_learnedFields(configuration.learned_fields)",
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "The run names the tracks of the version's training stations that it trains on.",
            ocl=(
                "new_run^add_trainingTracks(datasetVersions[configuration.dataset_version].training"
                "Tracks(configuration.learned_fields))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The run names its base model.",
            ocl="new_run^add_baseModel(models[configuration.base_model])",
            guard="configuration.base_model->notEmpty() (I-77)",
        ),
        Clause.postcondition(
            "Q16",
            "The run names the run it continues.",
            ocl="new_run^add_continuedFrom(trainingRuns[configuration.continues])",
            guard="the run continues another",
        ),
        Clause.postcondition(
            "Q17",
            "The run is Running.",
            ocl="new_run^set_state(#Running)",
            guard="this computer holds the training pack (S5 of D-1061)",
        ),
        Clause.postcondition(
            "Q18",
            "The run's period opens now and stays open while it runs.",
            ocl="new_run^set_period(Interval{TrustedClock.now(), null})",
            guard="the run starts now, since this computer holds the training pack",
        ),
        Clause.postcondition(
            "Q19",
            (
                "Without the training pack, the run is Queued until the pack is downloaded and its "
                "signature checks (D-1096)."
            ),
            ocl="new_run^set_state(#Queued)",
            guard="this computer lacks the training pack (S5 of D-1061; D-1096)",
        ),
    ),
)

TestContract = CONTRACT.tests()
