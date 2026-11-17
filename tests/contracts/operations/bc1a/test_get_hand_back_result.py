"""The contract tests of get_hand_back_result, an operation of Annotation.

The operation returns the closing of the assignment and the sequences that went back to the batch.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_hand_back_result",
    query=True,
    definitions=(
        Definition(
            "a_assignment",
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
            "An assignment with this identifier exists in Annotation's store (UC-05 main.4).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            (
                "Her hand-back of the assignment was made on this computer, so the result "
                "describes it (UC-05 main.4, UC-05 E2)."
            ),
            ocl="a_assignment.closing->notEmpty() or outboxHoldsHandBack(assignment)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, state, "
                "answers_kept, batch_on_offer, space_freed."
            ),
            ocl=(
                "Tuple{assignment = a_assignment.id, state = a_assignment.state, answers_kept = "
                "a_assignment.answers->select(o | o.counted)->size(), batch_on_offer = "
                "a_assignment.batch.onOffer, space_freed = "
                "MediaView.localSize(a_assignment.batch)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
