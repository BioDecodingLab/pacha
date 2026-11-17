"""The contract tests of get_training_dataset_version, an operation of Models.

The operation returns the dataset version that the model was trained on. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_training_dataset_version",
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
            "A model with this identifier exists (UC-25 E4.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: value.",
            ocl="models[model].trainingRun.datasetVersion.id",
        ),
    ),
)

TestContract = CONTRACT.tests()
