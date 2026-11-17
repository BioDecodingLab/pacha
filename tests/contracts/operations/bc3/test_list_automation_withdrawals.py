"""The contract tests of list_automation_withdrawals, an operation of Models.

The operation lists the automation withdrawals of the model, each with its category, who withdrew
it, when and why. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_automation_withdrawals",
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
            "A model with this identifier exists (UC-25 V7.2).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: category, withdrawn_by, "
                "withdrawn_at, reasons."
            ),
            ocl=(
                "models[model].decision.acceptedCategories->collect(c | "
                "models[model].decision.acceptedCategory[c].withdrawal)->select(w | "
                "w->notEmpty())->collect(w | Tuple{category = w.acceptedCategory.name(), "
                "withdrawn_by = w.withdrawnBy.id, withdrawn_at = w.withdrawnAt, reasons = "
                "w.reasons})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
