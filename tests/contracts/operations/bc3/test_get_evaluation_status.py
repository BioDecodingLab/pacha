"""The contract tests of get_evaluation_status, an operation of Models.

The operation returns whether the evaluation is still running, and how far it has got. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_evaluation_status",
    query=True,
    definitions=(
        Definition(
            "e",
            ocl="evaluations[evaluation]",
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
            "An evaluation with this identifier exists (UC-24 E1.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: state, progress, "
                "estimated_end, ran_by, failure_reason."
            ),
            ocl=(
                "Tuple{state = e.state, progress = TaskView.progressOf(e), estimated_end = "
                "TaskView.estimatedEndOf(e), ran_by = e.ranBy.id, failure_reason = e.stopReason}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
