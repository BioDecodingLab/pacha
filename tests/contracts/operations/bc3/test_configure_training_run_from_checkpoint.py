"""The contract tests of configure_training_run_from_checkpoint, an operation of Models.

The ML practitioner configures a new run that continues from the checkpoint of an Interrupted run,
or of a run cancelled within the last seven days, with the settings of the run it continues. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="configure_training_run_from_checkpoint",
    query=False,
    definitions=(
        Definition(
            "old",
            ocl="trainingRuns[continued_from]",
            reads="own store",
        ),
    ),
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
            "A training run with this identifier exists (UC-29 V4.1, UC-29 E19.2, UC-29 E20.2).",
            ocl="trainingRuns[continued_from]->notEmpty()",
            param="continued_from",
        ),
        Clause.precondition(
            "P3",
            (
                "The run is Interrupted, or was cancelled within the last seven days (UC-29 V4.1, "
                "UC-29 V8.2)."
            ),
            ocl=(
                "trainingRuns[continued_from].state = #Interrupted or "
                "(trainingRuns[continued_from].state = #Failed and "
                "trainingRuns[continued_from].checkpointKeptUntil > TrustedClock.now())"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.CheckpointUnreadable,
            "The run left no checkpoint this computer can read (UC-29 E18, D-816).",
            ocl=(
                "not checkpointReadable(trainingRuns[continued_from]) IMPLIES raise "
                "CheckpointUnreadable"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new training run exists, configured from the checkpoint.",
            ocl="new_run.new_instance_of(TrainingRun)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The run keeps the settings of the run it continues.",
            ocl="new_run^set_maxEpochs(old.maxEpochs)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The run keeps its learning rate.",
            ocl="new_run^set_learningRate(old.learningRate)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The run keeps its model size.",
            ocl="new_run^set_modelSize(old.modelSize)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The run keeps its input size.",
            ocl="new_run^set_inputSize(old.inputSize)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The run keeps its batch size, or takes the smaller one she accepted.",
            ocl=(
                "new_run^set_batchSize(if batch_size->notEmpty() then batch_size else "
                "old.batchSize endif)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The run keeps the seed of the run it continues.",
            ocl="new_run^set_seed(old.seed)",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The run keeps the rule that draws its training tracks.",
            ocl="new_run^set_trackDrawRule(old.trackDrawRule)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The run keeps its patience.",
            ocl="new_run^set_patience(old.patience)",
            guard="old.patience <> 10",
        ),
        Clause.postcondition(
            "Q10",
            "A run from scratch keeps its architecture.",
            ocl="new_run^set_architecture(old.architecture)",
            guard="the run continued has an architecture (I-77)",
        ),
        Clause.postcondition(
            "Q11",
            "The run trains on the same dataset version.",
            ocl="new_run^add_datasetVersion(old.datasetVersion)",
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The run names the person who configured it.",
            ocl="new_run^add_startedBy(ml_practitioner)",
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The run learns the same fields.",
            ocl="new_run^add_learnedFields(old.learnedFields)",
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "The run trains on the same tracks.",
            ocl="new_run^add_trainingTracks(old.trainingTracks)",
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The run keeps the base model of the run it continues.",
            ocl="new_run^add_baseModel(old.baseModel)",
            guard="the run continued has a base model (I-77)",
        ),
        Clause.postcondition(
            "Q16",
            "The run names the run it continues.",
            ocl="new_run^add_continuedFrom(old)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
