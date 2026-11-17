"""The contract tests of list_proposed_category_mappings, an operation of Models.

The operation lists the field values that PACHA proposes for each category of the model to import.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_proposed_category_mappings",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-28 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A job, an observation field, with this identifier exists (UC-28 main.1).",
            ocl="FieldView[job]->notEmpty()",
            param="job",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: model_category, mapped_value.",
            ocl=(
                "categoriesOf(model_to_import)->collect(c | Tuple{model_category = c, mapped_value "
                "= FieldValueView.closestTo(c, job)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
