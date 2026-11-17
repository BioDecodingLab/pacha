"""The contract tests of get_message, an operation of Annotation.

The operation returns one message with its author, time and text, or the mark that its text was
erased. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_message",
    query=True,
    definitions=(
        Definition(
            "a_message",
            ocl="messages[message]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 V7.2).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A message with this identifier exists in Annotation's store (UC-45 V7.2).",
            ocl="a_message->notEmpty()",
            param="message",
        ),
        Clause.precondition(
            "P3",
            "She may read the message (UC-45 V7.2).",
            ocl="a_message.readableBy(member)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: message, author, "
                "author_role, written_at, field, text, text_erased, reference, addressed_to_me, "
                "waiting_to_be_sent."
            ),
            ocl="a_message.view(member)",
        ),
    ),
)

TestContract = CONTRACT.tests()
