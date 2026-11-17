"""The contract tests of get_accepted_model, an operation of Models.

The operation returns the accepted model with its version, thresholds, metrics and automated
categories. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_accepted_model",
    query=True,
    definitions=(
        Definition(
            "m",
            ocl="models[model]",
            reads="own store",
        ),
        Definition(
            "a",
            ocl="m.decision",
            reads="own store",
        ),
    ),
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
            "A model with this identifier exists (UC-25 main.4, UC-25 V8.2).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.precondition(
            "P3",
            (
                "The model carries an acceptance; E5 starts from the same acceptance when a label "
                "at the test stations changes (UC-25 main.4, UC-25 E5)."
            ),
            ocl="models[model].decision.oclIsKindOf(Acceptance)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, version, state, "
                "thresholds, metrics, automated_categories, suggestion_categories, accepted_by, "
                "accepted_at."
            ),
            ocl=(
                "Tuple{model = model, version = m.version, state = m.state, thresholds = "
                "a.acceptedCategories->collect(c | Tuple{category = c, threshold = "
                "a.acceptedCategory[c].threshold}), metrics = a.acceptedCategories->collect(c | "
                "a.acceptedCategory[c].figures()), automated_categories = a.automatedNames(), "
                "suggestion_categories = a.suggestionNames(), accepted_by = a.decidedBy.id, "
                "accepted_at = a.decidedAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
