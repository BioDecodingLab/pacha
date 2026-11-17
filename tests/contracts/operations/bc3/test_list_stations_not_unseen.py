"""The contract tests of list_stations_not_unseen, an operation of Models.

The operation lists the test stations that the model saw during training, with the reason and the
model of its chain that saw each. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_stations_not_unseen",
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
            (
                "A model with this identifier exists, and its weights remain (UC-32 E7.1, UC-32 "
                "E14.1)."
            ),
            ocl="models[model]->notEmpty() and not models[model].weightsRetired",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "A dataset version with this identifier exists (UC-32 E7.1, UC-32 E14.1).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: station, reason, model.",
            ocl=(
                "datasetVersions[dataset_version].heldBackStations()->select(s | "
                "models[model].chainSaw(s))->collect(s | Tuple{station = s, reason = "
                "models[model].reasonSeen(s), model = models[model].chainModelThatSaw(s).id})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
