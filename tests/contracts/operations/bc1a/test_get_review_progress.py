"""The contract tests of get_review_progress, an operation of Annotation.

The operation returns how many fields of the review assignment she answered and how many she
escalated. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_review_progress",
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
            "A person with this identifier exists in the organisation (UC-16 V6.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "An assignment with this identifier exists in Annotation's store and the person "
                "holds it (UC-16 V6.1)."
            ),
            ocl="a->notEmpty() and a.holder.id = member",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            "The assignment holds a review batch (UC-16 V6.1).",
            ocl="a.oclIsKindOf(BatchAssignment) and a.batch.oclIsKindOf(ReviewBatch)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, answered, "
                "escalated."
            ),
            ocl=(
                "Tuple{assignment = a.id, answered = a.batch.fieldsAnsweredBy(member)->size(), "
                "escalated = a.batch.fieldsEscalatedBy(member)->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
