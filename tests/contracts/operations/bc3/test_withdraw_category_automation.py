"""The contract tests of withdraw_category_automation, an operation of Models.

The expert withdraws the automation of one or more categories of an Accepted model, with her
reasons; the categories become suggestions for annotators. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="withdraw_category_automation",
    query=False,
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
            "A model with this identifier exists (UC-25 V7.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "Each category named is an automated category of the model's acceptance (UC-25 V7.1).",
            ocl="categories->forAll(c | models[model].decision.acceptedCategory[c].automated)",
            param="categories",
        ),
        Clause.precondition(
            "P4",
            "The model is Accepted, or Current after an acceptance (UC-25 pre, UC-25 V7).",
            ocl="models[model].decision.oclIsKindOf(Acceptance)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "One withdrawal exists for each category.",
            ocl="categories->forAll(c | c.new_withdrawal.new_instance_of(AutomationWithdrawal))",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The withdrawal records when it was made.",
            ocl="new_withdrawal^set_withdrawnAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The withdrawal keeps her reasons.",
            ocl="new_withdrawal^set_reasons(reasons)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The withdrawal names the accepted category it ends the automation of.",
            ocl="new_withdrawal^add_acceptedCategory(models[model].decision.acceptedCategory[c])",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The withdrawal names the expert who made it.",
            ocl="new_withdrawal^add_withdrawnBy(expert)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
