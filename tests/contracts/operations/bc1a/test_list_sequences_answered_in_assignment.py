"""The contract tests of list_sequences_answered_in_assignment, an operation of Annotation.

The operation lists the sequences the annotator answered through her assignment, the latest first.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_sequences_answered_in_assignment",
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
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-02 V10.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.result(
            "The query returns its result.",
            ocl=(
                "a.answers->sortedBy(classificationTimestamp)->reverse()->collect(o | "
                "o.fieldOfASequence.sequence.id)->asOrderedSet()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
