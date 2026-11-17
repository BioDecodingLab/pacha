"""The contract tests of get_run_comparison, an operation of Models.

The operation returns the selected runs side by side: their settings, chosen epoch and, for each
learned field, the figures of each run and the recommended runs. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_run_comparison",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-31 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "Every training run named exists (UC-31 main.1).",
            ocl="training_runs->forAll(t | trainingRuns[t]->notEmpty())",
            param="training_runs",
        ),
        Clause.exception(
            "X1",
            errors.RunsNotFinished,
            "A selected run is not Finished (UC-31 E1, D-215).",
            ocl=(
                "training_runs->exists(t | trainingRuns[t].state <> #Finished) IMPLIES raise "
                "RunsNotFinished"
            ),
        ),
        Clause.exception(
            "X2",
            errors.RunsOnDifferentVersions,
            "The selected runs trained on different dataset versions (UC-31 E2, D-122, D-823).",
            ocl=(
                "training_runs->collect(t | trainingRuns[t].datasetVersion)->asSet()->size() > 1 "
                "IMPLIES raise RunsOnDifferentVersions"
            ),
        ),
        Clause.exception(
            "X3",
            errors.RunsShareNoField,
            "The selected runs share no learned field (UC-31 E3, D-122).",
            ocl=(
                "training_runs->collect(t | trainingRuns[t].learnedFields)->iterate(a, b | "
                "a->intersection(b))->isEmpty() IMPLIES raise RunsShareNoField"
            ),
        ),
        Clause.exception(
            "X4",
            errors.RunsWithoutValidation,
            "The runs' dataset version holds back no station (UC-31 E4, D-659).",
            ocl=(
                "training_runs->exists(t | not trainingRuns[t].datasetVersion.hasTestStations) "
                "IMPLIES raise RunsWithoutValidation"
            ),
        ),
        Clause.result(
            "The result holds the fields that its definition gives: runs, field_blocks.",
            ocl=(
                "Tuple{runs = training_runs->collect(t | Tuple{training_run = t, configuration = "
                "trainingRuns[t].configuration(), chosen_epoch = "
                "trainingRuns[t].bestEpoch.number}), field_blocks = "
                "sharedFields(training_runs)->collect(f | fieldComparison(f, training_runs))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
