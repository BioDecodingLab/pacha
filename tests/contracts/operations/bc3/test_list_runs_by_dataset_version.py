"""The contract tests of list_runs_by_dataset_version, an operation of Models.

The operation groups the selected runs by the dataset version they trained on. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_runs_by_dataset_version",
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
            "Every training run named exists (UC-31 E2.1).",
            ocl="training_runs->forAll(t | trainingRuns[t]->notEmpty())",
            param="training_runs",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: dataset_version, runs.",
            ocl=(
                "training_runs->collect(t | trainingRuns[t].datasetVersion)->asSet()->collect(v | "
                "Tuple{dataset_version = v.id, runs = training_runs->select(t | "
                "trainingRuns[t].datasetVersion = v)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
