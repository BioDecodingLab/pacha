"""The contract tests of get_category_comparison, an operation of Models.

The operation returns how the selected runs score on one category: precision, recall and F1 of each
run. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_category_comparison",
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
            "Every training run named exists (UC-31 V1.1).",
            ocl="training_runs->forAll(t | trainingRuns[t]->notEmpty())",
            param="training_runs",
        ),
        Clause.precondition(
            "P3",
            "A category value with this identifier exists (UC-31 V1.1).",
            ocl="FieldValueView[category]->notEmpty()",
            param="category",
        ),
        Clause.exception(
            "X1",
            errors.RunsNotFinished,
            "A selected run is not Finished (UC-31 E1, UC-31 V1.2).",
            ocl=(
                "training_runs->exists(t | trainingRuns[t].state <> #Finished) IMPLIES raise "
                "RunsNotFinished"
            ),
        ),
        Clause.exception(
            "X2",
            errors.RunsOnDifferentVersions,
            "The selected runs trained on different dataset versions (UC-31 E2, UC-31 V1.2).",
            ocl=(
                "training_runs->collect(t | trainingRuns[t].datasetVersion)->asSet()->size() > 1 "
                "IMPLIES raise RunsOnDifferentVersions"
            ),
        ),
        Clause.exception(
            "X3",
            errors.RunsShareNoField,
            "A selected run did not learn the field of the category (UC-31 E3, UC-31 V1.2).",
            ocl=(
                "training_runs->exists(t | not "
                "trainingRuns[t].learnedFields->includes(FieldView.fieldOf(category))) IMPLIES "
                "raise RunsShareNoField"
            ),
        ),
        Clause.exception(
            "X4",
            errors.RunsWithoutValidation,
            "The runs' dataset version holds back no station (UC-31 E4, UC-31 V1.2).",
            ocl=(
                "training_runs->exists(t | not trainingRuns[t].datasetVersion.hasTestStations) "
                "IMPLIES raise RunsWithoutValidation"
            ),
        ),
        Clause.result(
            "The result holds the fields that its definition gives: category, run_figures.",
            ocl=(
                "Tuple{category = FieldValueView[category].name, run_figures = "
                "training_runs->collect(t | "
                "trainingRuns[t].bestEpoch.categoryMetric[category]->collect(m | "
                "Tuple{training_run = t, precision = m.precision, recall = m.recall, f1 = m.f1}))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
