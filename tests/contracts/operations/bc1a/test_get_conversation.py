"""The contract tests of get_conversation, an operation of Annotation.

The operation returns the messages on the sequence that the person may read, and how many are hidden
from her. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_conversation",
    query=True,
    definitions=(
        Definition(
            "seq_fields",
            ocl="fields->select(f | f.sequence.id = sequence)",
            reads="own store, Sequence.fields",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A sequence with this identifier exists, read through the Media view (UC-45 "
                "main.1, UC-45 V3.2, UC-45 V8.5)."
            ),
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.exception(
            "X1",
            errors.ConversationNotReadable,
            "She may not read any message of the sequence (UC-45 E1).",
            ocl=(
                "not seq_fields->exists(f | f.messagesReadableBy(member)->notEmpty() or "
                "f.readableBy(member)) IMPLIES raise ConversationNotReadable"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence, messages, "
                "hidden_message_counts."
            ),
            ocl=(
                "Tuple{sequence = MediaView.heading(sequence, member), messages = "
                "seq_fields->collect(f | f.messagesReadableBy(member))->sortedBy(m | "
                "m.writtenAt)->collect(m | m.view(member)), hidden_message_counts = "
                "seq_fields->select(f | not f.readableBy(member))->collect(f | Tuple{field = "
                "f.field.id, count = f.messages->size()})}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
