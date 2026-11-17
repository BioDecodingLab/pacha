"""The contract tests of end_batch, an operation of Annotation.

The operation ends the assignment when the holder closes her batch, which completes it. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="end_batch",
    query=False,
    definitions=(
        Definition(
            "a_assignment",
            ocl="assignments[assignment]",
            reads="own store",
        ),
        Definition(
            "a_batch",
            ocl="a_assignment.batch",
            reads="own store, Batch.assignments",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-02 V12.2).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            (
                "She holds the assignment, and every sequence of it has an answer or a flag (UC-02 "
                "V12.1, UC-02 V12.2)."
            ),
            ocl="a_assignment.holder.id = holder and a_batch.countSequencesLeft(holder) = 0",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The assignment gains the moment she ended it; its state Complete follows from "
                "that moment."
            ),
            ocl="a_assignment^set_completedAt(TrustedClock.now())",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
