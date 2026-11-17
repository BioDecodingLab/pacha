"""The contract tests of hand_back_overdue_assignments, an operation of Annotation.

The operation hands back every assignment whose time limit has passed at the given moment. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="hand_back_overdue_assignments",
    query=False,
    definitions=(
        Definition(
            "a_overdue",
            ocl=(
                "assignments->select(a | (a.state = #Issued or a.state = #BeingWorked) and "
                "a.timeLimit->notEmpty() and a.issuedAt + a.timeLimit < now)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "The moment given is the trusted clock's time (UC-05 V4.1, D-371).",
            ocl="now = TrustedClock.now()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new hand-back exists.",
            ocl="new_closing.new_instance_of(HandBack)",
            guard="for each assignment whose time limit has passed (UC-05 V4.1)",
        ),
        Clause.postcondition(
            "Q2",
            "The hand-back closes that assignment.",
            ocl="new_closing^add_assignment(a_overdue)",
            guard="for each overdue assignment",
        ),
        Clause.postcondition(
            "Q3",
            "The hand-back records when it closed the assignment.",
            ocl="new_closing^set_closedAt(now)",
            guard="for each overdue assignment",
        ),
        Clause.postcondition(
            "Q4",
            "The hand-back carries the reason that her time ran out.",
            ocl="new_closing^set_reason(#herTimeRanOut)",
            guard="for each overdue assignment",
        ),
    ),
)

TestContract = CONTRACT.tests()
