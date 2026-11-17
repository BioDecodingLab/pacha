"""The contract tests of delete_batch, an operation of Annotation.

The operation deletes a batch that holds no answers and frees its sequences. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="delete_batch",
    query=False,
    definitions=(
        Definition(
            "a_batch",
            ocl="batches[batch]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 V2.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-06 V2.1).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.precondition(
            "P3",
            "Nobody holds the batch, and it has no answers (UC-06 V2.1, D-518).",
            ocl=(
                "a_batch.assignments->select(a | a.state = #Issued or a.state = "
                "#BeingWorked)->isEmpty() and a_batch.assignments.answers->isEmpty()"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The batch keeps the date it was deleted; its state Deleted follows from it and "
                "its sequences are free for a new partition (nothing is destroyed in place)."
            ),
            ocl="a_batch^set_deletedAt(TrustedClock.now())",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
