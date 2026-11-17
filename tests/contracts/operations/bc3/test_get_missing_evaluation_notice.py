"""The contract tests of get_missing_evaluation_notice, an operation of Models.

The operation returns why the model cannot be accepted: it has no evaluation, or its evaluation is
unfinished, failed, cancelled or reviewed as not worth accepting. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_missing_evaluation_notice",
    query=True,
    definitions=(
        Definition(
            "m",
            ocl="models[model]",
            reads="own store",
        ),
        Definition(
            "e",
            ocl="m.evaluations->sortedBy(ranAt)->last()",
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
            "A model with this identifier exists (UC-25 E1.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: reason, evaluation, state.",
            ocl=(
                "if m.evaluations->isEmpty() then Tuple{reason = #NoEvaluation, evaluation = null, "
                "state = null} else Tuple{reason = e.missingReason(), evaluation = e.id, state = "
                "e.state} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
