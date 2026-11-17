"""The contract tests of list_ready_replies, an operation of Annotation.

The operation lists the ready-made replies that the author may send. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_ready_replies",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 V6.1).",
            ocl="PeopleView[author]->notEmpty()",
            param="author",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: text.",
            ocl="ReadyReply->collect(r | Tuple{text = r})",
        ),
    ),
)

TestContract = CONTRACT.tests()
