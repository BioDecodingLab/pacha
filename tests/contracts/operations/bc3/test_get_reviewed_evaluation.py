"""The contract tests of get_reviewed_evaluation, an operation of Models.

The operation returns the evaluation with its verdict, reasons and reviewer. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_reviewed_evaluation",
    query=True,
    definitions=(
        Definition(
            "v",
            ocl="evaluations[evaluation].verdict",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-24 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "An evaluation with this identifier exists (UC-24 main.4, UC-24 E3.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, state, "
                "verdict, reasons, reviewed_by, reviewed_at."
            ),
            ocl=(
                "Tuple{evaluation = evaluation, state = if v->isEmpty() then #Unreviewed else "
                "#Reviewed endif, verdict = v.value, reasons = v.reasons, reviewed_by = "
                "v.reviewedBy.id, reviewed_at = v.reviewedAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
