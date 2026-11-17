"""The contract tests of list_batch_needs, an operation of Annotation.

The operation lists how many people each batch still needs. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_batch_needs",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every batch named exists in Annotation's store (UC-07 main.1).",
            ocl="batches->forAll(b | self.batches[b]->notEmpty())",
            param="batches",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, answers_needed, "
                "more_people_allowed."
            ),
            ocl=(
                "batches->select(b | b.state = #Open)->collect(b | Tuple{batch = b.id, "
                "answers_needed = b.answersNeeded(), more_people_allowed = b.morePeopleAllowed()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
