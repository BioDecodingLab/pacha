"""The contract tests of get_batch_change_result, an operation of Annotation.

The operation returns what became of the batch and of its sequences after a change. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="get_batch_change_result",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 V6.2).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-06 V6.2).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batches, "
                "assignments_closed, sequences_freed, answers_discarded, fields_reopened, counted, "
                "earlier_act."
            ),
            ocl="actResult(coordinator, batch)",
        ),
    ),
)

TestContract = CONTRACT.tests()
