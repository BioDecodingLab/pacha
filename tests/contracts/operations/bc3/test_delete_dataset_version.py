"""The contract tests of delete_dataset_version, an operation of Models.

The author or a coordinator deletes a version generated wrongly that no training run, evaluation or
package uses. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="delete_dataset_version",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-08 V1.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A dataset version with this identifier exists (UC-08 V1.1).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.exception(
            "X1",
            errors.DatasetVersionNotYours,
            "The person is neither the version's author nor a coordinator (UC-08 V1.1).",
            ocl=(
                "datasetVersions[dataset_version].generatedBy <> member and not "
                "PeopleView[member].rolesInForce->exists(r | r = #Coordinator) IMPLIES raise "
                "DatasetVersionNotYours"
            ),
        ),
        Clause.exception(
            "X2",
            errors.DatasetVersionInUse,
            (
                "A training run names the version, an evaluation rests on it, a model's declared "
                "training names it, or another version extends it (UC-08 V1.1, D-216, D-527, "
                "D-922)."
            ),
            ocl=(
                "(datasetVersions[dataset_version].trainingRuns->notEmpty() or "
                "datasetVersions[dataset_version].evaluations->notEmpty() or "
                "datasetVersions[dataset_version].modelsDeclaring->notEmpty() or "
                "datasetVersions[dataset_version].extensions->notEmpty()) IMPLIES raise "
                "DatasetVersionInUse"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The dataset version is removed.",
            ocl="datasetVersions[dataset_version]^destroy()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
