"""The contract tests of get_assignment_closing, an operation of Annotation.

The operation returns how the assignment closed: hand-back, reassignment or cancellation. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_assignment_closing",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="assignments[assignment]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-05 pre).",
            ocl="PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-05 E2.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            "She holds the assignment (UC-05 E1.1).",
            ocl="a_assignment.holder.id = holder",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, state, "
                "closed_at, reason."
            ),
            ocl=(
                "Tuple{assignment = a.id, state = a.state, closed_at = if a.closing->notEmpty() "
                "then a.closing.closedAt else a.completedAt endif, reason = a.closing.reason}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
