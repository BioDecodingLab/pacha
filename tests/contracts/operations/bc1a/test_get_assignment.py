"""The contract tests of get_assignment, an operation of Annotation.

The operation returns the assignment with its batch, state and sequences left. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_assignment",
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
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-02 V12.3).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, batch, code, "
                "kind, state, sequences_left, media_size, holder, sequence_count."
            ),
            ocl="a.summarise(holder)",
        ),
    ),
)

TestContract = CONTRACT.tests()
