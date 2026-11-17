"""The contract tests of erase_message_text, an operation of Annotation.

The operation creates the erasure of a message's text, with the coordinator's reason; the mark
«mensaje eliminado» keeps its place. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="erase_message_text",
    query=False,
    definitions=(
        Definition(
            "a_message",
            ocl="messages[message]",
            reads="own store",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[coordinator]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 V7.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A message with this identifier exists in Annotation's store (UC-45 V7.1).",
            ocl="a_message->notEmpty()",
            param="message",
        ),
        Clause.precondition(
            "P3",
            (
                "She holds the coordinator role, since only a coordinator may erase a message's "
                "text, her own included (UC-45 post, UC-45 V7.1, D-957)."
            ),
            ocl="a_person.rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P4",
            "The message has no erasure yet (UC-45 V7.1, UC-45 V7.2).",
            ocl="a_message.erasure->isEmpty()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new erasure exists.",
            ocl="new_erasure.new_instance_of(MessageErasure)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The erasure is of that message; the message keeps its fingerprint (D-953).",
            ocl="new_erasure^add_message(a_message)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "She signed the erasure.",
            ocl="new_erasure^add_erasedBy(coordinator)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The erasure records when it was made.",
            ocl="new_erasure^set_erasedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The erasure keeps her reason.",
            ocl="new_erasure^set_reason(reason)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
