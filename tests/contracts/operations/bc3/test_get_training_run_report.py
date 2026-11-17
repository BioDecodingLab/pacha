"""The contract tests of get_training_run_report, an operation of Models.

The operation returns the epochs, metrics and chosen checkpoint of a training run, with its
settings, split and, for a Failed run, why it failed. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_training_run_report",
    query=True,
    definitions=(
        Definition(
            "r",
            ocl="trainingRuns[training_run]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-30 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A training run with this identifier exists (UC-30 main.1, UC-30 V4.1).",
            ocl="trainingRuns[training_run]->notEmpty()",
            param="training_run",
        ),
        Clause.precondition(
            "P3",
            (
                "The run is Finished or Failed; a run that is Running, Interrupted or waiting in "
                "the queue shows its progress, its interruption or its queue position through "
                "their own queries (UC-30 main.1, UC-30 E1, UC-30 E2, UC-30 E3)."
            ),
            ocl=(
                "trainingRuns[training_run].state = #Finished or trainingRuns[training_run].state "
                "= #Failed"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: training_run, "
                "configuration, state, duration, split, epochs, best_epoch, stop_message, model, "
                "compute_time, latest_evaluation, chosen_epochs, computer, continues, failure."
            ),
            ocl=(
                "Tuple{training_run = training_run, configuration = r.configuration(), state = "
                "r.state, duration = r.period.length(), split = r.datasetVersion.runSplit(), "
                "epochs = r.epochs->collect(e | e.figures()), best_epoch = r.bestEpoch.number, "
                "stop_message = r.stopMessage(), model = r.model.id, compute_time = r.computeTime, "
                "latest_evaluation = r.model.latestEvaluation().figure(), chosen_epochs = "
                "r.chosenEpochs(), computer = TaskView.computerOf(r), continues = "
                "r.continuedFrom.asContinuedRun(), failure = if r.state = #Failed then "
                "r.failedRunView() else null endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
