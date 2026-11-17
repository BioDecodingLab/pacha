"""The contract tests of list_values_not_named, an operation of Models.

The operation lists the field values that the model's categories do not name, so the expert sees
what would stop being proposed. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_values_not_named",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-26 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A job, an observation field, with this identifier exists (UC-26 main.3, UC-26 V1.1).",
            ocl="FieldView[job]->notEmpty()",
            param="job",
        ),
        Clause.precondition(
            "P3",
            "A model with this identifier exists (UC-26 main.3, UC-26 V1.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: value.",
            ocl=(
                "fields[job].currentModel.mappingValues()->reject(v | "
                "models[model].mappingValues()->includes(v))->collect(v | v.id)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
