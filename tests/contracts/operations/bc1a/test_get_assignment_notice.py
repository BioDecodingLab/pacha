"""The contract tests of get_assignment_notice, an operation of Annotation.

The operation returns the notice that tells why the assignment can no longer be worked as before.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_assignment_notice",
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
            "An assignment with this identifier exists in Annotation's store (UC-02 E4.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, kind, reason, "
                "sequences_left, answers_counted."
            ),
            ocl=(
                "Tuple{assignment = a.id, kind = a.noticeKind(), reason = a.closing.reason, "
                "sequences_left = a.batch.countSequencesLeft(annotator), answers_counted = not "
                "a.answers->exists(o | o.notCountedReason = #discardedByACoordinator)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
