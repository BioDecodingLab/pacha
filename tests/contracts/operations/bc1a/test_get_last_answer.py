"""The contract tests of get_last_answer, an operation of Annotation.

The operation returns when the holder of the assignment last answered. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_last_answer",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="assignments[assignment]",
            reads="own store",
        ),
        Definition(
            "noticeDays",
            ocl="Organisation.assignmentIdleDays",
            reads="the organisation's settings (Organisation.assignmentIdleDays, 14 by default)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 V1.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-07 V1.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: answered_at, "
                "within_notice_days."
            ),
            ocl=(
                "Tuple{answered_at = a.lastAnswerAt, within_notice_days = "
                "a.lastAnswerAt->notEmpty() and TrustedClock.now() - a.lastAnswerAt < noticeDays}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
