"""The contract tests of list_dataset_version_categories, an operation of Models.

The operation lists the categories that the dataset version carries. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_dataset_version_categories",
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
            "A dataset version with this identifier exists (UC-32 E1.1).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: value.",
            ocl="datasetVersions[dataset_version].categories()->collect(c | c.id)",
        ),
    ),
)

TestContract = CONTRACT.tests()
