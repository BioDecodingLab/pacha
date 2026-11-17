"""The contract tests of list_reviewed_evaluations, an operation of Models.

The operation lists the evaluations of the model that carry a verdict, each with its dataset
version, verdict, recommended verdict and test stations. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_reviewed_evaluations",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-25 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-25 V3.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, "
                "dataset_version, verdict, recommended, test_stations."
            ),
            ocl=(
                "models[model].evaluations->select(e | e.verdict->notEmpty())->collect(e | "
                "Tuple{evaluation = e.id, dataset_version = e.datasetVersion.id, verdict = "
                "e.verdict.value, recommended = e.recommendedVerdict, test_stations = "
                "e.datasetVersion.stationsInGroup(1)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
