"""The contract tests of list_evaluations_of_model, an operation of Models.

The operation lists the evaluations of the model on the dataset version, each with its designs,
state and verdict. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_evaluations_of_model",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-32 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists, and its weights remain (UC-32 E6.1).",
            ocl="models[model]->notEmpty() and not models[model].weightsRetired",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "A dataset version with this identifier exists (UC-32 E6.1).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, designs, "
                "state, verdict."
            ),
            ocl=(
                "evaluations->select(e | e.model = models[model] and e.datasetVersion = "
                "datasetVersions[dataset_version])->collect(e | Tuple{evaluation = e.id, designs = "
                "e.designs(), state = e.state, verdict = e.verdict.value})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
